#!/usr/bin/env python3
"""Token use per Claude Code session and per application sent, from the local transcripts.

  python tools/token_report.py [--since YYYY-MM-DD] [--sources] [--breakdown [N]] [--simulate [160k]]

Reads ~/.claude/projects/<this project>/*.jsonl (main sessions) and <session>/subagents/*.jsonl (agents).
"processed" = input + cache_read + cache_write tokens: everything the model read, turn by turn. The whole
context is re-read on every turn, so processed tokens grow with context size x number of turns; that is
the number the token-efficiency work (docs/token_efficiency_report.md) targets.
Applications sent are tracker rows whose status is past `drafted`, counted by their tracker date, so the
per-day table divides that day's processed tokens by that day's applications.

--sources    which tool families filled the main context (share of context growth).
--breakdown  per command / file / browser action (top N, default 25): context growth it caused (real token
             deltas between turns; the model's own output, incl. tool-call inputs, is its own source) and
             its re-read cost (growth x turns that carried it until the next compaction).
--simulate   replays every main session with compaction triggering at the given context size (default 160k)
             and compares processed tokens with what really happened. Assumes a compaction resets the context
             to the session's start + min(40k, 35% of the trigger) and costs one extra pass of ctx + 20k.
"""
from __future__ import annotations

import collections
import csv
import glob
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJ = Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))
SENT = {"applied", "interview", "offer", "hired", "rejected", "no_response", "no response", "offer_declined"}
IMAGE_CHARS = 1300  # weight of a screenshot when one turn's growth is split between several tool results
DROP = 0.6  # a turn whose context falls below 60% of the previous one is a compaction
TRACK_ARG = re.compile(r"--track[ =]+([a-z][a-z0-9_-]*)")
DEFAULT_TRACK = "internship"
OUTPUT = "model output"
OTHER = "user / system text"
READ_PARTS = ("site_quirks", "screening", "candidate-profile", "apply_playbook", "PIPELINE", "project-modules",
              "project_modules", "interview_signals", "SKILL", "CLAUDE")


def tool_key(name):
    """Coarse family (--sources)."""
    if name.startswith("mcp__claude-in-chrome__"):
        return "browser"
    if name.startswith("mcp__claude_ai_Gmail__"):
        return "gmail"
    if name in ("Bash", "PowerShell"):
        return "shell"
    return name.split("__")[-1].lower()


def fine_key(name, inp):
    """Fine source (--breakdown): the script and subcommand, the file read, the browser action."""
    inp = inp or {}
    if name in ("Bash", "PowerShell"):
        c = re.sub(r"^(cd|Set-Location) [^&;\n]+(&&|;)\s*", "", (inp.get("command") or "").strip())
        if re.match(r"(?:python3?|py)\s+(-c\b|-\s|<<|-$)", c) or (c.startswith("python") and "<<" in c.split("\n")[0]):
            return "shell: inline python"
        m = re.match(r"(?:python3?|py)\s+(\S+)\s*(\S*)", c)
        if m:
            sub = m.group(2) if m.group(2) and not m.group(2).startswith(("-", '"', "'")) else ""
            return f"shell: {Path(m.group(1)).name} {sub}".strip()
        m = re.match(r"bun run \S*?([\w-]+-search)/\S+\s+(\w+)", c)
        if m:
            return f"shell: bun {m.group(1)} {m.group(2)}"
        return "shell: " + (c.split()[0] if c else "?")
    if name.startswith("mcp__claude-in-chrome__"):
        n = name.split("__")[-1]
        return "browser: computer." + str(inp.get("action")) if n == "computer" else "browser: " + n
    if name.startswith("mcp__claude_ai_Gmail__"):
        return "gmail: " + name.split("__")[-1]
    if name == "Read":
        p = (inp.get("file_path") or "").replace("\\", "/")
        for part in READ_PARTS:
            if part in p:
                return "read: " + part
        return "read: *" + (Path(p).suffix or Path(p).name)
    return name.split("__")[-1]


def size(content):
    if isinstance(content, str):
        return len(content)
    n = 0
    for c in content or []:
        if isinstance(c, dict):
            n += len(c.get("text", "")) if c.get("type") == "text" else (IMAGE_CHARS if c.get("type") == "image" else 500)
    return n


def _lines(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        yield from fh


def scan(path):
    """One transcript -> session stats, plus the per-turn context sizes and growth parts (for attribute())."""
    seen, ctxs, tools, pending = {}, [], {}, []
    out_by_msg, first_ts, last_out = {}, None, 0
    track_hits = collections.Counter()  # --track <name> in the session's commands -> which track it worked on
    growth = []  # per turn i>=1: list of (fine key, coarse key, tokens) that grew the context before turn i
    for line in _lines(path):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        first_ts = first_ts or d.get("timestamp")
        m = d.get("message") or {}
        if d.get("type") == "assistant":
            u = m.get("usage") or {}
            mid = m.get("id")
            out_by_msg[mid] = max(out_by_msg.get(mid, 0), u.get("output_tokens") or 0)
            if mid and mid not in seen:
                ctx = (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
                if ctx:
                    if ctxs:
                        growth.append(_split(ctx - ctxs[-1], ctx < DROP * ctxs[-1], last_out, pending))
                    seen[mid] = ctx
                    ctxs.append(ctx)
                    pending = []
            last_out = u.get("output_tokens") or 0
            for c in m.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    name = c.get("name", "")
                    tools[c["id"]] = (fine_key(name, c.get("input")), tool_key(name))
                    for t in TRACK_ARG.findall(json.dumps(c.get("input") or {})):
                        track_hits[t] += 1
        elif d.get("type") == "user" and isinstance(m.get("content"), list):
            for c in m["content"]:
                if isinstance(c, dict) and c.get("type") == "tool_result":
                    fk, ck = tools.get(c.get("tool_use_id"), ("?", "?"))
                    pending.append((fk, ck, max(1, size(c.get("content")))))
    return {"date": (first_ts or "")[:10], "turns": len(ctxs), "first": ctxs[0] if ctxs else 0,
            "avg": sum(ctxs) // len(ctxs) if ctxs else 0, "peak": max(ctxs) if ctxs else 0,
            "processed": sum(seen.values()), "output": sum(out_by_msg.values()), "ctxs": ctxs, "growth": growth,
            "track": track_hits.most_common(1)[0][0] if track_hits else DEFAULT_TRACK}


def per_track(since: str = "") -> dict[str, int]:
    """Tokens processed per track since a date (main sessions + their subagents). A session belongs to the track
    named most often in its `--track` arguments (none: the default track). Used by tools/learn.py."""
    out = collections.Counter()
    for f in glob.glob(str(PROJ / "*.jsonl")):
        s = scan(f)
        if not s["turns"] or s["date"] < since:
            continue
        agents = sum(scan(a)["processed"] for a in glob.glob(str(Path(f[:-6]) / "subagents" / "*.jsonl")))
        out[s["track"]] += s["processed"] + agents
    return dict(out)


def _split(delta, compacted, last_out, pending):
    """Divide one turn's real context growth: the previous answer's output first, the rest across the tool
    results in proportion to their size (or user/system text when there were none). Compactions add nothing."""
    if compacted or delta <= 0:
        return []
    out = min(last_out, delta)
    parts = [(OUTPUT, "output", out)] if out else []
    rest = delta - out
    if rest > 0:
        tot = sum(n for *_, n in pending)
        parts += [(fk, ck, rest * n / tot) for fk, ck, n in pending] if tot else [(OTHER, "user/system", rest)]
    return parts


def attribute(ctxs, growth, sources=None, breakdown=None):
    """Add context growth per family to `sources` (Counter) and per fine source to `breakdown`
    (dict key -> [calls, growth, re-read cost])."""
    # turns that re-read growth added before turn i: from i to the next compaction (exclusive)
    end, ends = len(ctxs), [0] * len(ctxs)
    for i in range(len(ctxs) - 1, -1, -1):
        ends[i] = end
        if i and ctxs[i] < DROP * ctxs[i - 1]:
            end = i
    for i, parts in enumerate(growth, start=1):
        for fk, ck, tok in parts:
            if sources is not None and ck not in ("output", "user/system"):
                sources[ck] += tok
            if breakdown is not None:
                b = breakdown.setdefault(fk, [0, 0.0, 0.0])
                b[0] += 1
                b[1] += tok
                b[2] += tok * (ends[i] - i)


def simulate(ctxs, trigger):
    """Processed tokens for one session if compaction had triggered at `trigger` (see module doc)."""
    if not ctxs:
        return 0
    start, reset = ctxs[0], ctxs[0] + min(40_000, 0.35 * trigger)
    ctx = total = ctxs[0]
    for prev, cur in zip(ctxs, ctxs[1:]):
        if cur >= DROP * prev:  # real compactions are replaced by the simulated ones
            ctx += cur - prev
        if ctx > trigger:
            total += ctx + 20_000
            ctx = max(start, reset)
        total += ctx
    return int(total)


def M(n):
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1e3:.0f}k"


def _num_after(argv, flag, default):
    if flag not in argv:
        return None
    i = argv.index(flag) + 1
    if i < len(argv) and re.fullmatch(r"\d+[kK]?", argv[i]):
        v = argv[i].lower()
        return int(v[:-1]) * 1000 if v.endswith("k") else int(v)
    return default


def main(argv):
    since = argv[argv.index("--since") + 1] if "--since" in argv else ""
    sources = collections.Counter() if "--sources" in argv else None
    top = _num_after(argv, "--breakdown", 25)
    breakdown = {} if top is not None else None
    trigger = _num_after(argv, "--simulate", 160_000)
    day = collections.Counter()
    real = sim = 0
    print(f"{'session':9} {'date':10} {'turns':>5} {'start':>6} {'avg ctx':>7} {'peak':>6} {'processed':>9} {'agents':>6} {'agent proc':>10} {'output':>7}")
    for f in sorted(glob.glob(str(PROJ / "*.jsonl")), key=os.path.getmtime):
        s = scan(f)
        if not s["turns"] or s["date"] < since:
            continue
        attribute(s["ctxs"], s["growth"], sources, breakdown)
        if trigger:
            real, sim = real + s["processed"], sim + simulate(s["ctxs"], trigger)
        agents = [scan(a) for a in glob.glob(str(Path(f[:-6]) / "subagents" / "*.jsonl"))]
        ap, ao = sum(a["processed"] for a in agents), sum(a["output"] for a in agents)
        day[s["date"]] += s["processed"] + ap
        print(f"{Path(f).stem[:8]:9} {s['date']:10} {s['turns']:>5} {M(s['first']):>6} {M(s['avg']):>7} {M(s['peak']):>6} "
              f"{M(s['processed']):>9} {len(agents):>6} {M(ap):>10} {M(s['output'] + ao):>7}")
    sent = collections.Counter()
    with open(ROOT / "job_search_tracker.csv", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r.get("status") in SENT:
                sent[r.get("date", "")] += 1
    print(f"\n{'date':10} {'processed':>9} {'apps sent':>9} {'per app':>8}")
    tp = ta = 0
    for d in sorted(day):
        n = sent.get(d, 0)
        tp, ta = tp + day[d], ta + n
        print(f"{d:10} {M(day[d]):>9} {n:>9} {M(day[d] / n) if n else '-':>8}")
    if ta:
        print(f"{'all':10} {M(tp):>9} {ta:>9} {M(tp / ta):>8}")
    if sources:
        t = sum(sources.values()) or 1
        print("\nmain-context growth by source:", ", ".join(f"{k} {100 * v / t:.0f}%" for k, v in sources.most_common(8)))
    if breakdown:
        tg = sum(b[1] for b in breakdown.values()) or 1
        tc = sum(b[2] for b in breakdown.values()) or 1
        print(f"\n{'source':40} {'calls':>6} {'growth':>7} {'share':>6} {'re-read':>8} {'share':>6}")
        for k, (n, g, c) in sorted(breakdown.items(), key=lambda kv: -kv[1][2])[:top]:
            print(f"{k[:40]:40} {n:>6} {M(g):>7} {100 * g / tg:>5.1f}% {M(c):>8} {100 * c / tc:>5.1f}%")
    if trigger and real:
        print(f"\nsimulated compaction at {M(trigger)}: main sessions {M(real)} -> {M(sim)} processed "
              f"({100 * (sim - real) / real:+.0f}%)")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])

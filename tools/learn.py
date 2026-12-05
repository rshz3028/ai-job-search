#!/usr/bin/env python3
"""Self-improving loop: make a track cheaper as it matures by compiling repeated model decisions into config.

  python tools/pipeline.py learn --track T              # measure, mine rules, calibrate, set maturity, write recipe
  python tools/pipeline.py learn --track T --dry-run    # report only, change nothing
  python tools/pipeline.py learn --track T --revert N   # undo learned change N (config + db + changelog)
  python tools/pipeline.py learn --track T --list       # learned changes, proposals and the last metrics
  python tools/pipeline.py learn --track T --accept N   # turn proposal N into an active rule (--reject N: never again)

Runs at the end of every batch (/autopilot, next to split_tracker.py). What it does, in order:
 1. Measure: tokens for the track since the last run (tools/token_report.py per_track), sends, postings skipped
    after reading -> one jobsdb track_metrics row (tokens per sent application = the headline number).
 2. Skip reasons -> title rules: words and word pairs that appear in >= MIN_SUPPORT titles the model skipped after
    reading and in no applied/drafted/queued title, and that are not part of the track's own search queries.
    Each one is back-tested on the labelled history (precision 100% on that history, no sent posting lost), then
    added to the config "learned" list (read by tracks.common.config_gate at rank time) when the model named the
    term in its skip reasons (it caused the skips); a term that only co-occurs becomes a proposal for the user
    (--accept / --reject). Waiting fits that match an active rule are discarded with its id. MAX_RULES per run.
 3. Threshold: if fits scoring below some score were skipped >= 80% of the time once read and none of them was sent,
    "learned_min" rises to that score (rank_jobs.py only ever raises DEFAULT_MIN with it).
 4. Maturity: new (< 20 sent) -> stable -> mature (>= 100 sent and skip-after-read <= 15%), in the track header.
    Mature tracks read the generated one-screen recipe data/tracks/<t>.recipe.md instead of the full playbook.
 5. Regression: a learned rule after which tokens per sent rose > 20% in the two following runs is reverted.

Guardrails: it only tightens filters, raises the threshold and shortens context. It never touches "limits",
"rules", hard rules or document checks (user-owned). Every change is logged to data/tracks/<t>.changelog.md and
can be reverted. Generated files live in data/ (user layer, gitignored).
"""
from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobsdb  # noqa: E402
import tracks  # noqa: E402
from tracks.common import fold  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "data" / "tracks"
MIN_SUPPORT = 3     # skipped titles a term needs before it becomes a rule
MAX_RULES = 5       # new rules per run
POSITIVE = ("applied", "drafted", "queued")
# skips about the posting's state or the portal, not its content: nothing to learn from the title
NOT_CONTENT = re.compile(r"closed|expired|duplicate|captcha|no longer|on hold|filled|not applyable|redirect|"
                         r"nxdomain|404|login|account|already", re.I)
STOP = set("""a an and au aux avec de des du en et for h f hf in la le les of on or par pour sur the to un une
with x m w d l at by from paris france stage intern internship stagiaire student etudiant job emploi poste temps
partiel part time cdi cdd""".split())


# ---------------- storage ----------------
def changelog(track: str, line: str) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with (OUT_DIR / f"{track}.changelog.md").open("a", encoding="utf-8") as f:
        f.write(f"- {jobsdb.now()} {line}\n")


def save_config(track: str, cfg: dict) -> None:
    (tracks.CONFIG_DIR / f"{track}.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n",
                                                     encoding="utf-8")


def log_change(con, track: str, kind: str, rule: str, evidence: dict, status: str = "active") -> int:
    cur = con.execute("INSERT INTO learned(ts, track, kind, rule, status, evidence) VALUES (?,?,?,?,?,?)",
                      (jobsdb.now(), track, kind, rule, status, json.dumps(evidence, ensure_ascii=False)))
    con.commit()
    return cur.lastrowid


# ---------------- 1. measure ----------------
def measure(con, track: str) -> dict:
    last = con.execute("SELECT ts FROM track_metrics WHERE track=? ORDER BY id DESC LIMIT 1", (track,)).fetchone()
    since = last[0][:10] if last else ""
    try:
        import token_report
        tokens = int(token_report.per_track(since).get(track, 0))
    except Exception:  # transcripts unreadable: metrics without tokens are still useful
        tokens = 0
    q = "SELECT COUNT(*) FROM postings WHERE track=? AND updated>=? AND "
    sent = con.execute(q + "stage='applied'", (track, since)).fetchone()[0]
    skipped = con.execute(q + "stage='discarded' AND reason LIKE 'skipped%'", (track, since)).fetchone()[0]
    per = tokens // sent if sent else 0
    return {"since": since, "tokens": tokens, "sent": sent, "skipped_after_read": skipped, "per_sent": per}


def record(con, track: str, m: dict) -> None:
    con.execute("INSERT INTO track_metrics(ts, track, since, tokens, steps, sent, replies, skipped_after_read, "
                "per_sent) VALUES (?,?,?,?,?,?,?,?,?)", (jobsdb.now(), track, m["since"], m["tokens"], "", m["sent"],
                                                         0, m["skipped_after_read"], m["per_sent"]))
    con.commit()


# ---------------- 2. skip reasons -> rules ----------------
def terms(title: str) -> set[str]:
    w = [x for x in re.findall(r"[a-z0-9+#]+", fold(title or "")) if len(x) >= 3 and x not in STOP]
    return set(w) | {f"{a} {b}" for a, b in zip(w, w[1:])}


def query_words(cfg: dict) -> set[str]:
    out = set()
    for fam in cfg.get("families", []):
        for q in (fam.get("en") or []) + (fam.get("fr") or []) + (fam.get("profile") or []):
            out |= set(re.findall(r"[a-z0-9+#]+", fold(q)))
    return out


def module_words(track: str) -> set[str]:
    """Every word the track's module scores or gates on (upper-case lists, dicts, regexes): never a learned kill."""
    out = set()
    mod = tracks.get(track)
    for name in dir(mod):
        if not name.isupper():
            continue
        v = getattr(mod, name)
        items = v.pattern if isinstance(v, re.Pattern) else v
        if isinstance(items, dict):
            items = " ".join(map(str, items)) + " " + " ".join(map(str, items.values()))
        elif isinstance(items, (list, tuple, set, frozenset)):
            items = " ".join(map(str, items))
        if isinstance(items, str):
            out |= set(re.findall(r"[a-z0-9+#]{3,}", fold(items)))
    return out


def labelled(con, track: str):
    neg = [r for r in con.execute("SELECT id, title, reason FROM postings WHERE track=? AND stage='discarded' AND "
                                  "reason LIKE 'skipped%'", (track,)) if not NOT_CONTENT.search(r["reason"] or "")]
    pos = con.execute(f"SELECT id, title FROM postings WHERE track=? AND stage IN {POSITIVE}", (track,)).fetchall()
    return neg, pos


def mine(con, track: str, cfg: dict) -> list[dict]:
    neg, pos = labelled(con, track)
    pos_terms = collections.Counter(t for r in pos for t in terms(r["title"]))
    protected = query_words(cfg) | module_words(track)
    for r in con.execute(f"SELECT hits FROM postings WHERE track=? AND stage IN {POSITIVE}", (track,)):
        protected |= set(re.findall(r"[a-z0-9+#]{3,}", fold(r["hits"] or "")))
    known = {r.get("rx") for r in cfg.get("learned", [])} | {
        r["rule"] for r in con.execute("SELECT rule FROM learned WHERE track=? AND status='rejected'", (track,))}
    support, why, cause = collections.Counter(), collections.defaultdict(collections.Counter), collections.Counter()
    for r in neg:
        reason = fold(r["reason"] or "")
        for t in terms(r["title"]):
            support[t] += 1
            why[t][(r["reason"] or "").split(":", 1)[-1].strip()[:60]] += 1
            cause[t] += all(w[:5] in reason for w in t.split())  # the model named the term when it skipped
    out = []
    for t, n in support.most_common():
        if n < MIN_SUPPORT or len(out) >= MAX_RULES:
            break
        if pos_terms[t] or any(w in protected for w in t.split()):
            continue
        rx = r"\b" + re.escape(t) + r"\b"
        if rx in known or any(t in o["term"] or o["term"] in t for o in out):
            continue  # a pair already covered by one of its words (or the reverse) adds nothing
        # back-test on every labelled posting (also skips whose reason was not about content)
        crx = re.compile(rx)
        lost = [r["id"] for r in pos if crx.search(fold(r["title"] or ""))]
        if lost:
            continue
        # auto only when the term caused most of the skips; a term that merely co-occurs is a proposal
        out.append({"term": t, "rx": rx, "support": n, "why": why[t].most_common(1)[0][0],
                    "auto": cause[t] >= max(2, n // 2)})
    return out


def apply_rules(con, track: str, cfg: dict, found: list[dict]) -> list[str]:
    lines = []
    proposed = {r["rule"] for r in con.execute("SELECT rule FROM learned WHERE track=? AND status IN "
                                               "('proposed','rejected')", (track,))}
    for f in found:
        ev = {"support": f["support"], "applied_lost": 0, "top_reason": f["why"]}
        if not f["auto"]:
            if f["rx"] not in proposed:
                lid = log_change(con, track, "title_rule", f["rx"], ev, status="proposed")
                changelog(track, f"#{lid} proposed title rule `{f['rx']}` (support {f['support']}, co-occurs with "
                                 f"skips but was not their stated cause): accept with `learn --accept {lid}`")
                lines.append(f"proposal #{lid} {f['term']!r} (support {f['support']}: {f['why']})")
            continue
        lid = log_change(con, track, "title_rule", f["rx"], ev)
        why = f"title '{f['term']}': skipped {f['support']}x after reading ({f['why']})"
        cfg.setdefault("learned", []).append({"id": lid, "rx": f["rx"], "why": why, "where": "title"})
        crx = re.compile(f["rx"])
        demoted = 0
        for r in con.execute("SELECT id, title FROM postings WHERE track=? AND stage='fit'", (track,)).fetchall():
            if crx.search(fold(r["title"] or "")):
                con.execute("UPDATE postings SET stage='discarded', reason=?, updated=? WHERE id=?",
                            (f"deal-breaker: learned#{lid} {why}", jobsdb.now(), r["id"]))
                demoted += 1
        con.commit()
        changelog(track, f"#{lid} title rule `{f['rx']}`: support {f['support']}, 0 sent lost, "
                         f"{demoted} waiting fits discarded")
        lines.append(f"rule #{lid} {f['term']!r} (support {f['support']}, {demoted} fits dropped)")
    return lines


# ---------------- 3. threshold ----------------
def calibrate(con, track: str, base: int) -> int | None:
    """Lowest score s >= base such that read fits scoring below s were skipped >= 80% and never sent."""
    rows = con.execute("SELECT score, stage, reason FROM postings WHERE track=? AND score IS NOT NULL AND "
                       "(stage IN ('applied','drafted','queued') OR (stage='discarded' AND reason LIKE 'skipped%'))",
                       (track,)).fetchall()
    best = None
    for s in range(base + 5, base + 31, 5):
        below = [r for r in rows if r["score"] < s]
        if len(below) < 2 * MIN_SUPPORT:
            continue
        sent = sum(r["stage"] in POSITIVE for r in below)
        if sent == 0 and sum(not NOT_CONTENT.search(r["reason"] or "") for r in below) >= 0.8 * len(below):
            best = s
    return best


# ---------------- 4. maturity + recipe ----------------
def maturity(con, track: str) -> tuple[str, int, float]:
    sent = con.execute("SELECT COUNT(*) FROM postings WHERE track=? AND stage='applied'", (track,)).fetchone()[0]
    neg, _ = labelled(con, track)
    rate = len(neg) / (len(neg) + sent) if (neg or sent) else 0.0
    level = "new" if sent < 20 else "mature" if sent >= 100 and rate <= 0.15 else "stable"
    return level, sent, rate


def recipe(con, track: str, cfg: dict, level: str) -> Path:
    h = cfg.get("track", {})
    top = con.execute("SELECT reason, COUNT(*) n FROM postings WHERE track=? AND stage='discarded' AND reason LIKE "
                      "'skipped%' GROUP BY reason ORDER BY n DESC LIMIT 6", (track,)).fetchall()
    portals = con.execute("SELECT portal, COUNT(*) n FROM postings WHERE track=? AND stage='applied' GROUP BY portal "
                          "ORDER BY n DESC LIMIT 6", (track,)).fetchall()
    L = [f"# {track} recipe (generated by tools/learn.py; do not edit; maturity {level})", "",
         f"{h.get('label', track)}. Kind {h.get('kind')}, documents: {h.get('documents') or '-'}.",
         f"Rules: {', '.join(h.get('rules', [])) or '-'}. Threshold: {cfg.get('learned_min') or 'module default'}.", "",
         "## Loop", f"1. `python tools/pipeline.py next --track {track}` -> best fit.",
         "2. Read the posting once; gate it (rules above). Skip with a specific reason (it trains the next rules).",
         f"3. Draft/send with {h.get('documents') or 'the track documents'}; site notes: python tools/ats quirks <apply url>.",
         "4. Record (`app.py done|queue ... --id`), then the next one.", "",
         "## Where sends came from", ", ".join(f"{r['portal']} {r['n']}" for r in portals) or "-", "",
         "## Skip reasons still reaching the model (fix the source or let learn make rules)"]
    L += [f"- {r['n']}x {(r['reason'] or '')[9:90]}" for r in top]
    L += ["", f"## Learned rules ({len(cfg.get('learned', []))})"]
    L += [f"- #{r.get('id')} {r.get('why', '')[:90]}" for r in cfg.get("learned", [])]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    p = OUT_DIR / f"{track}.recipe.md"
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    return p


# ---------------- 5. revert / regression ----------------
def revert(con, track: str, lid: int, why: str = "by hand") -> int:
    r = con.execute("SELECT * FROM learned WHERE id=? AND track=?", (lid, track)).fetchone()
    if not r or r["status"] != "active":
        print(f"learn: no active change #{lid} on {track}")
        return 1
    cfg = tracks.config(track)
    if r["kind"] == "title_rule":
        cfg["learned"] = [x for x in cfg.get("learned", []) if x.get("id") != lid]
        n = con.execute("UPDATE postings SET stage='fit', reason='', updated=? WHERE track=? AND stage='discarded' "
                        "AND reason LIKE ?", (jobsdb.now(), track, f"deal-breaker: learned#{lid} %")).rowcount
    else:  # threshold
        prev = json.loads(r["evidence"] or "{}").get("previous")
        if prev:
            cfg["learned_min"] = prev
        else:
            cfg.pop("learned_min", None)
        n = 0
    save_config(track, cfg)
    con.execute("UPDATE learned SET status='reverted' WHERE id=?", (lid,))
    con.commit()
    changelog(track, f"#{lid} reverted ({why}); {n} postings restored to fit")
    print(f"learn: #{lid} reverted, {n} postings back to fit")
    return 0


def decide_proposal(con, track: str, lid: int, accept: bool) -> int:
    r = con.execute("SELECT * FROM learned WHERE id=? AND track=? AND status='proposed'", (lid, track)).fetchone()
    if not r:
        print(f"learn: no proposal #{lid} on {track}")
        return 1
    if not accept:
        con.execute("UPDATE learned SET status='rejected' WHERE id=?", (lid,))
        con.commit()
        changelog(track, f"#{lid} proposal rejected by the user (never proposed again)")
        print(f"learn: #{lid} rejected")
        return 0
    ev = json.loads(r["evidence"] or "{}")
    con.execute("UPDATE learned SET status='superseded' WHERE id=?", (lid,))
    con.commit()
    term = r["rule"].replace(r"\b", "").replace("\\", "")
    cfg = tracks.config(track)
    apply_rules(con, track, cfg, [{"term": term, "rx": r["rule"], "support": ev.get("support", 0),
                                  "why": ev.get("top_reason", ""), "auto": True}])
    save_config(track, cfg)
    print(f"learn: #{lid} accepted as an active rule")
    return 0


def regressions(con, track: str) -> list[int]:
    """Active changes after which tokens per sent rose > 20% in both of the next two runs."""
    out = []
    ms = con.execute("SELECT ts, per_sent FROM track_metrics WHERE track=? AND per_sent>0 ORDER BY id",
                     (track,)).fetchall()
    for c in con.execute("SELECT id, ts FROM learned WHERE track=? AND status='active'", (track,)):
        before = [m["per_sent"] for m in ms if m["ts"] < c["ts"]]
        after = [m["per_sent"] for m in ms if m["ts"] >= c["ts"]][:2]
        if before and len(after) == 2 and all(a > 1.2 * before[-1] for a in after):
            out.append(c["id"])
    return out


# ---------------- main ----------------
def run(con, track: str, dry: bool = False) -> int:
    cfg = tracks.config(track)
    m = measure(con, track)
    print(f"learn [{track}] since {m['since'] or 'start'}: {m['tokens'] / 1e6:.1f}M tokens, {m['sent']} sent, "
          f"{m['skipped_after_read']} skipped after reading" +
          (f", {m['per_sent'] / 1e6:.2f}M per sent" if m["per_sent"] else ""))
    found = mine(con, track, cfg)
    base = max(tracks.get(track).DEFAULT_MIN, int(cfg.get("learned_min") or 0))
    th = calibrate(con, track, base)
    level, sent, rate = maturity(con, track)
    if dry:
        for f in found:
            print(f"  would {'add' if f['auto'] else 'propose'} rule {f['rx']} (support {f['support']}: {f['why']})")
        if th:
            print(f"  would raise the threshold {base} -> {th}")
        print(f"  maturity {level} ({sent} sent, {rate:.0%} skipped after reading)")
        return 0
    record(con, track, m)
    for lid in regressions(con, track):
        revert(con, track, lid, "tokens per sent rose > 20% for two runs")
        cfg = tracks.config(track)
    for line in apply_rules(con, track, cfg, found):
        print("  " + line)
    if th:
        lid = log_change(con, track, "threshold", str(th), {"previous": cfg.get("learned_min")})
        cfg["learned_min"] = th
        changelog(track, f"#{lid} threshold {base} -> {th} (fits below were skipped >= 80%, none sent)")
        print(f"  threshold #{lid} {base} -> {th}")
    old = cfg.setdefault("track", {}).get("maturity")
    cfg["track"]["maturity"] = level
    if old != level:
        changelog(track, f"maturity {old or 'unset'} -> {level} ({sent} sent, {rate:.0%} skipped after reading)")
    save_config(track, cfg)
    print(f"  maturity {level} ({sent} sent, {rate:.0%} skipped after reading); recipe "
          f"{recipe(con, track, cfg, level).as_posix()}")
    return 0


def list_changes(con, track: str) -> int:
    for r in con.execute("SELECT id, ts, kind, rule, status FROM learned WHERE track=? ORDER BY id", (track,)):
        print(f"#{r['id']} {r['ts'][:10]} {r['status']:8} {r['kind']:11} {r['rule']}")
    for r in con.execute("SELECT ts, tokens, sent, skipped_after_read, per_sent FROM track_metrics WHERE track=? "
                         "ORDER BY id DESC LIMIT 5", (track,)):
        print(f"metrics {r['ts'][:10]}: {r['tokens'] / 1e6:.1f}M tokens, {r['sent']} sent, "
              f"{r['skipped_after_read']} skipped after reading, {r['per_sent'] / 1e6:.2f}M per sent")
    return 0


def main(con, track: str, rest: list[str]) -> int:
    if "--revert" in rest:
        return revert(con, track, int(rest[rest.index("--revert") + 1]))
    for flag, ok in (("--accept", True), ("--reject", False)):
        if flag in rest:
            return decide_proposal(con, track, int(rest[rest.index(flag) + 1]), ok)
    if "--list" in rest:
        return list_changes(con, track)
    return run(con, track, dry="--dry-run" in rest)


if __name__ == "__main__":
    jobsdb.utf8_out()
    a = list(sys.argv[1:])
    t = tracks.from_argv(a)
    sys.exit(main(jobsdb.connect(), t, a))

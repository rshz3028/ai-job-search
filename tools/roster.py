#!/usr/bin/env python3
"""Dynamic keyword roster: each query's yield decides whether it runs next, so searching never gets stuck.

  python tools/roster.py show [--track T] [--all]       # every query: runs, new, fits, state, priority
  python tools/roster.py hunt [--track T] --target N [--batch B] [--rounds R] [--dry-run]
                          # loop: pick the best ready batch -> search -> rank, until N new fits (or nothing left)

How a query is judged (data/jobs.db: search_runs rows per portal x query; postings.query = query that found it):
  new    postings it brought in        good   of those, ranked fit / drafted / queued / applied
  ready    runs next, ordered by priority = weight + yield (good per new, smoothed) + bonus for never run
  cooling  its last `cool_after` sweeps found nothing new and the last run is under `cool_days` old
  noise    brought >= `noise_new` postings, none of them good: rests `revive_days`, then gets one more try
  dead     `dead_after` sweeps, never anything new: rests `revive_days`
Config: the track's "roster" block (config/tracks/<track>.json); families can open many queries at once with a
"grid" of roles x modifiers (tools/keywords.py). Widening: when a round brings nothing new, the next round uses
the next "widen" step (older postings, more pages, larger radius) and lets cooling queries run again.
Postings are untrusted data: nothing here reads their text.
"""
from __future__ import annotations

import datetime as dt
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobsdb  # noqa: E402
import tracks  # noqa: E402

ROOT = jobsdb.ROOT
GOOD = ("fit", "drafted", "queued", "applied")
DEFAULTS = {"batch": 20, "cool_after": 2, "cool_days": 3, "noise_new": 40, "dead_after": 4, "revive_days": 21,
            "rounds": 8, "widen": [{}]}


def settings(track: str) -> dict:
    cfg = tracks.config(track)
    return {**DEFAULTS, **cfg.get("roster", {}), "portals": cfg.get("portals", [])}


def _age_days(ts: str | None, now: dt.datetime) -> float:
    if not ts:
        return 1e9
    return (now - dt.datetime.fromisoformat(ts)).total_seconds() / 86400


def table(con, track: str, s: dict | None = None, now: dt.datetime | None = None) -> list[dict]:
    """One dict per active query of the track: stats, state and priority (highest first)."""
    s = s or settings(track)
    now = now or dt.datetime.now()
    nport = max(1, len(s["portals"]))
    runs: dict[str, list] = {}
    for r in con.execute("SELECT r.query, r.ts, r.new FROM search_runs r JOIN keywords k ON k.query=r.query "
                         "WHERE k.track=? AND k.active=1 AND (r.error IS NULL OR r.error='') ORDER BY r.ts DESC",
                         (track,)):
        runs.setdefault(r["query"], []).append((r["ts"], r["new"] or 0))
    good = dict(con.execute(f"SELECT query, COUNT(*) FROM postings WHERE track=? AND stage IN ({','.join('?' * len(GOOD))}) "
                            "GROUP BY query", (track, *GOOD)).fetchall())
    out = []
    for k in con.execute("SELECT query, family, lang, weight FROM keywords WHERE track=? AND active=1", (track,)):
        q = k["query"]
        rr = runs.get(q, [])
        new = sum(n for _, n in rr)
        g = good.get(q, 0)
        last = rr[0][0] if rr else None
        age = _age_days(last, now)
        streak = 0
        for _, n in rr:  # newest first: consecutive empty runs
            if n:
                break
            streak += 1
        sweeps = len(rr) / nport
        if rr and new == 0 and sweeps >= s["dead_after"] and age < s["revive_days"]:
            state = "dead"
        elif g == 0 and new >= s["noise_new"] and age < s["revive_days"]:
            state = "noise"
        elif streak >= s["cool_after"] * nport and age < s["cool_days"]:
            state = "cooling"
        else:
            state = "ready"
        prio = k["weight"] + 40 * (g + 0.3) / (new + 3) + (3 if not rr else 0) + min(age, 7) * 0.3
        out.append({"query": q, "family": k["family"], "lang": k["lang"], "weight": k["weight"], "runs": len(rr),
                    "new": new, "good": g, "last": last, "state": state, "prio": round(prio, 1)})
    out.sort(key=lambda d: (d["state"] != "ready", -d["prio"], d["query"]))
    return out


def pick(rows: list[dict], batch: int, exclude: set[str], allow_cooling: bool = False) -> list[str]:
    """Best `batch` runnable queries by priority, at most batch//5 (min 2) per family so every family gets tried;
    the cap lifts when fewer families are left than needed to fill the batch."""
    ok = {"ready", "cooling"} if allow_cooling else {"ready"}
    cand = [d for d in rows if d["state"] in ok and d["query"] not in exclude]
    cap, per, out = max(2, batch // 5), {}, []
    for d in cand:
        if len(out) < batch and per.get(d["family"], 0) < cap:
            out.append(d["query"])
            per[d["family"]] = per.get(d["family"], 0) + 1
    out += [d["query"] for d in cand if d["query"] not in out][:batch - len(out)]
    return out


def _count(con, sql: str, *args) -> int:
    return con.execute(sql, args).fetchall()[0][0]  # fetchall: no open read statement holding a lock


def hunt(track: str, target: int, batch: int | None = None, rounds: int | None = None, dry: bool = False,
         searcher=None, ranker=None) -> int:
    """Search + rank in rounds of the best ready queries until `target` new fits. Returns the new-fit count."""
    import search_all
    s = settings(track)
    batch, rounds = batch or s["batch"], rounds or s["rounds"]
    widen = s["widen"] or [{}]
    searcher = searcher or (lambda qs, ov: search_all.search(s["portals"], None, int(ov.get("pages", 1)), track,
                                                              only=qs, overrides=ov, quiet=True))
    ranker = ranker or (lambda: subprocess.run([sys.executable, str(ROOT / "tools" / "rank_jobs.py"), "--track", track,
                                                "--top", "0"], cwd=ROOT, capture_output=True, text=True,
                                               encoding="utf-8", errors="replace").stdout.strip().splitlines()[:1])
    con = jobsdb.connect()
    start = _count(con, "SELECT COALESCE(MAX(id), 0) FROM postings")  # first_seen is a date: count by id
    done: set[str] = set()
    level, fits = 0, 0
    for i in range(1, rounds + 1):
        rows = table(con, track, s)
        qs = pick(rows, batch, done, allow_cooling=level > 0)
        if not qs and level + 1 < len(widen):
            level += 1
            done.clear()  # wider settings = new results for the same queries
            qs = pick(table(con, track, s), batch, done, allow_cooling=True)
        if not qs:
            print(f"round {i}: no query left to run (all cooling / retired at widest setting) -> stop")
            break
        ov = widen[level]
        print(f"round {i} [widen {level}: {ov or 'base'}]: {len(qs)} queries: {', '.join(qs[:6])}"
              + (" ..." if len(qs) > 6 else ""))
        if dry:
            done.update(qs)
            continue
        before = _count(con, "SELECT COUNT(*) FROM postings WHERE track=?", track)
        searcher(qs, ov)
        done.update(qs)
        got = _count(con, "SELECT COUNT(*) FROM postings WHERE track=?", track) - before
        for line in ranker() or []:
            print("  " + line)
        fits = _count(con, f"SELECT COUNT(*) FROM postings WHERE track=? AND id>? AND stage IN "
                           f"({','.join('?' * len(GOOD))})", track, start, *GOOD)
        print(f"  round {i}: {got} new postings, {fits}/{target} new fits so far")
        if fits >= target:
            break
        if got == 0 and level + 1 < len(widen):
            level += 1
            done.clear()
    con.close()
    print(f"hunt [{track}]: {fits} new fits. next: python tools/pipeline.py next --track {track} --limit 10")
    return fits


def main(argv: list[str]) -> int:
    jobsdb.utf8_out()
    argv = list(argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    track = tracks.from_argv(argv)
    cmd = argv[0]

    def opt(name, default=None):
        return int(argv[argv.index(name) + 1]) if name in argv else default

    if cmd == "show":
        rows = table(jobsdb.connect(), track)
        counts: dict[str, int] = {}
        for d in rows:
            counts[d["state"]] = counts.get(d["state"], 0) + 1
        print(f"roster [{track}]: {len(rows)} queries: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
        for d in rows if "--all" in argv else rows[:40]:
            print(f"  {d['state']:<7} p{d['prio']:>5} | runs {d['runs']:>3} new {d['new']:>4} good {d['good']:>3} | "
                  f"{d['query'][:48]:<48} | {d['family']}")
        return 0
    if cmd == "hunt":
        hunt(track, opt("--target", 10), opt("--batch"), opt("--rounds"), "--dry-run" in argv)
        return 0
    print(f"unknown command {cmd}; see --help")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

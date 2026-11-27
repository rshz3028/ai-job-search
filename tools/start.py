#!/usr/bin/env python3
"""Session start in one call (replaces inbox_state + next_job + stats + claims as separate commands).

  python tools/start.py [--limit 3]

Prints at most ~8 lines: inbox freshness, internship counts, open claims, queued items, next jobs (one line each).
Everything runs in this one process (no child Python per section), so it costs one interpreter start.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import tracker  # noqa: E402


def section(label: str, fn) -> None:
    """Run one section; a failure prints one line instead of hiding the rest of the start screen."""
    try:
        fn()
    except Exception as e:  # noqa: BLE001 - the start screen must always finish
        print(f"{label}: error {type(e).__name__}: {str(e)[:120]}")


def inbox() -> None:
    import inbox_state
    print("inbox:", inbox_state.status_line()[:110])


def counts() -> None:
    h, recs, _, _ = tracker.load()
    c = Counter(r[6] for r in recs[1:] if len(r) > 6 and r[4] == "internship")
    sent = sum(v for k, v in c.items() if k not in ("drafted", "withdrawn"))
    print(f"internships: {sent} sent ({c['applied']} applied, {c['interview']} interview, {c['rejected']} rejected), "
          f"{c['drafted']} drafted not sent")


def claims_and_queue() -> None:
    claims = ROOT / "trackers" / "session_claims.md"
    if claims.exists():
        live = [l.strip()[:100] for l in claims.read_text(encoding="utf-8").splitlines() if "running" in l]
        print(f"claims running: {len(live)}" + (" | " + " || ".join(live[-2:]) if live else ""))
    q = ROOT / "documents" / "manual_apply_queue.md"
    if q.exists():
        open_q = [l for l in q.read_text(encoding="utf-8").splitlines() if l.startswith("- ") and "[DONE" not in l]
        print(f"manual queue: {len(open_q)} open")


def next_jobs(limit: int) -> None:
    import jobsdb
    import pipeline
    con = jobsdb.connect()
    try:
        pipeline.nxt(con, limit, "internship")  # pipeline database (docs/PIPELINE.md)
        print(jobsdb.stats(con))
    finally:
        con.close()


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 3
    section("inbox", inbox)
    section("internships", counts)
    section("claims", claims_and_queue)
    if limit == 0:
        return
    section("next", lambda: next_jobs(limit))


if __name__ == "__main__":
    main(sys.argv[1:])

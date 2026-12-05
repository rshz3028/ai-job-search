#!/usr/bin/env python3
"""Session start in one call (replaces inbox_state + next_job + stats + claims as separate commands).

  python tools/start.py [--limit 3]

Prints a short screen: inbox freshness, tracker counts and next jobs per active track (tools/tracks: paused tracks
are left out), open claims, queued items.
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
    line = inbox_state.status_line()
    print("inbox:", line[:110])
    if line.startswith("due"):
        # Read both inboxes over IMAP and print the digest here (tools/inbox_triage.py); marks the check only
        # when every inbox was read. Inboxes without an app password print NOT CHECKED: check those by hand.
        import inbox_triage
        if any(inbox_triage._password(a) for a in inbox_triage.accounts()):
            inbox_triage.digest(None, mark=True)
        else:
            print("inbox: no IMAP app password yet -> ! python tools/inbox.py set <email> (then inbox.py test)")


def setup() -> None:
    """One line while the essentials (profile, an own track, inbox passwords) are missing (tools/bootstrap.py)."""
    import bootstrap
    line = bootstrap.setup_line()
    if line:
        print(line)


def counts() -> None:
    import tracks
    h, recs, _, _ = tracker.load()
    for t in tracks.names(active_only=True):
        rt = tracks.meta(t)["role_type"]
        c = Counter(r[6] for r in recs[1:] if len(r) > 6 and r[4] == rt)
        sent = sum(v for k, v in c.items() if k not in ("drafted", "withdrawn"))
        print(f"{t}: {sent} sent ({c['applied']} applied, {c['interview']} interview, {c['rejected']} rejected), "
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
    import tracks
    con = jobsdb.connect()
    try:
        for t in tracks.names(active_only=True):  # pipeline database (docs/PIPELINE.md)
            pipeline.nxt(con, limit, t)
        print(jobsdb.stats(con))
    finally:
        con.close()


def main(argv):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else 3
    section("setup", setup)
    section("inbox", inbox)
    section("counts", counts)
    section("claims", claims_and_queue)
    if limit == 0:
        return
    section("next", lambda: next_jobs(limit))


if __name__ == "__main__":
    main(sys.argv[1:])

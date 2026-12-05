"""Speed-ups that must not change results: parallel per-portal search, in-process session start,
and app.py --id (records the application and marks the posting in one call).

Temporary SQLite files and fake portals only: no network, no real tracker or db.
"""
from __future__ import annotations

import io
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import app  # noqa: E402
import jobsdb  # noqa: E402
import search_all  # noqa: E402
import seen  # noqa: E402
import start
import tracks  # noqa: E402

REAL_CONNECT, REAL_GATE = jobsdb.connect, jobsdb.IntakeGate


class NoHits:
    def find(self, company, title, url=""):
        return None


def hit(n, portal):
    return {"company": f"Co{portal}{n}", "title": f"Stage embarqué {n}", "url": f"https://{portal}.example/j/{n}",
            "location": "Paris", "posted": ""}


class DbCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)  # cleanups run last-in first-out: every db closes before this
        self.path = Path(self.tmp.name) / "jobs.db"
        self.con = jobsdb.connect(self.path)
        self.addCleanup(self.con.close)


class ParallelSearch(DbCase):
    def setUp(self):
        super().setUp()
        for q, lang, w in (("stage embarqué", "fr", 9), ("embedded intern", "en", 8)):
            self.con.execute("INSERT INTO keywords(query, lang, weight, active, track) VALUES (?,?,?,1,'internship')",
                             (q, lang, w))
        self.con.commit()

    def run_search(self, portals, fns, pages=1):
        opened = []

        def connect(path=None):
            opened.append(REAL_CONNECT(self.path))
            return opened[-1]
        self.addCleanup(lambda: [c.close() for c in opened])  # Windows cannot delete an open db file
        out = io.StringIO()
        with mock.patch.dict(search_all.PORTALS, fns), mock.patch.object(search_all, "PAUSE", 0), \
                mock.patch.object(jobsdb, "connect", connect), \
                mock.patch.object(jobsdb, "IntakeGate", lambda lk=None: REAL_GATE(NoHits())), \
                mock.patch.object(search_all.tracks, "config", lambda t: {}), redirect_stdout(out):
            rc = search_all.search(portals, None, pages, "internship")
        return rc, out.getvalue()

    def test_every_result_stored_and_logged(self):
        fns = {"linkedin": lambda q, p, c: [hit(i, "li" + q[:3]) for i in range(3)],
               "hellowork": lambda q, p, c: [hit(i, "hw" + q[:3]) for i in range(2)]}
        rc, out = self.run_search(["linkedin", "hellowork"], fns)
        self.assertEqual(rc, 0)
        # linkedin runs both queries (3 each); hellowork is FR_ONLY so only the fr query (2)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM postings").fetchone()[0], 8)
        runs = self.con.execute("SELECT portal, COUNT(*) FROM search_runs GROUP BY portal").fetchall()
        self.assertEqual(dict((r[0], r[1]) for r in runs), {"linkedin": 2, "hellowork": 1})
        lines = out.splitlines()
        self.assertEqual(lines[0], "linkedin: 6 results, 6 new")  # summaries in portal order
        self.assertEqual(lines[1], "hellowork: 2 results, 2 new")

    def test_portals_fetch_concurrently(self):
        started = threading.Event()

        def slow(q, p, c):  # blocks until the other portal has started: deadlocks if run sequentially
            if not started.wait(5):
                raise RuntimeError("portals ran one after another")
            return [hit(1, "a" + q[:3])]

        def fast(q, p, c):
            started.set()
            return [hit(1, "b" + q[:3])]
        _, out = self.run_search(["linkedin", "freehire"], {"linkedin": slow, "freehire": fast})
        self.assertNotIn("error", out)

    def test_error_and_paging_kept(self):
        calls = []

        def pages(q, p, c):
            calls.append(p)
            if p == 2:
                raise OSError()
            return [hit(i, f"p{p}{q[:3]}") for i in range(10)]  # a full page -> ask for the next
        _, out = self.run_search(["linkedin"], {"linkedin": pages}, pages=3)
        self.assertEqual(calls, [1, 2, 1, 2])  # page 2 fails (0 hits) -> stop that query
        self.assertIn("linkedin: 20 results, 20 new, 2 errors", out)
        errs = [r[0] for r in self.con.execute("SELECT error FROM search_runs WHERE error!=''")]
        self.assertEqual(errs, ["OSError", "OSError"])



class StartInProcess(unittest.TestCase):
    def test_no_child_python(self):
        hdr = ["date", "company", "x", "role", "role_type", "y", "status"]
        recs = [hdr, ["d", "A", "", "r", "internship", "", "applied"], ["d", "B", "", "r", "internship", "", "drafted"]]
        out = io.StringIO()
        with mock.patch.object(subprocess, "run", side_effect=AssertionError("spawned a process")), \
                mock.patch.object(start.tracker, "load", lambda: (hdr, recs, "", [])),                 mock.patch.object(tracks, "names", lambda active_only=False: ["internship"]), redirect_stdout(out):
            start.main(["--limit", "0"])
        text = out.getvalue()
        self.assertRegex(text, r"(?m)^inbox: (fresh|due)")
        self.assertIn("internship: 1 sent (1 applied, 0 interview, 0 rejected), 1 drafted not sent", text)

    def test_failing_section_does_not_stop_the_rest(self):
        out = io.StringIO()
        with mock.patch.object(start.tracker, "load", side_effect=OSError("locked")), redirect_stdout(out):
            start.main(["--limit", "0"])
        self.assertIn("counts: error OSError: locked", out.getvalue())
        self.assertIn("inbox:", out.getvalue())


class AppMarksPosting(DbCase):
    def setUp(self):
        super().setUp()
        jobsdb.upsert(self.con, company="Acme", title="Stage", url="https://x.example/1")
        self.con.commit()
        self.pid = self.con.execute("SELECT id FROM postings").fetchone()[0]

    def mark(self, pid, what, reason=""):
        out = io.StringIO()
        with mock.patch.object(jobsdb, "connect", lambda path=None: REAL_CONNECT(self.path)), \
                redirect_stdout(out):
            app.mark_db(pid, what, reason)
        return out.getvalue(), self.con.execute("SELECT stage, reason FROM postings WHERE id=?", (self.pid,)).fetchone()

    def test_none_is_a_no_op(self):
        out, row = self.mark(None, "applied")
        self.assertEqual((out, row["stage"]), ("", "found"))

    def test_applied_then_drafted_does_not_downgrade(self):
        self.mark(self.pid, "applied")
        out, row = self.mark(self.pid, "drafted")
        self.assertEqual(row["stage"], "applied")
        self.assertIn("stays applied", out)

    def test_queued_keeps_reason(self):
        _, row = self.mark(self.pid, "queued", "captcha at login")
        self.assertEqual((row["stage"], row["reason"]), ("queued", "queued: captcha at login"))

    def test_db_failure_only_warns(self):
        with mock.patch.object(jobsdb, "connect", side_effect=OSError("locked")):
            out = io.StringIO()
            with redirect_stdout(out):
                app.mark_db(self.pid, "applied")
        self.assertIn("WARN db mark", out.getvalue())

    def test_pop_opt(self):
        args = ["12", "site", "--id", "7", "conf"]
        self.assertEqual(app.pop_opt(args, "--id"), "7")
        self.assertEqual(args, ["12", "site", "conf"])
        self.assertIsNone(app.pop_opt(args, "--form"))


if __name__ == "__main__":
    unittest.main()

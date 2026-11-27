"""tools/roster.py: query states from yield, family-capped batches, and the hunt loop (fake search/rank, temp db)."""
from __future__ import annotations

import datetime as dt
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import jobsdb  # noqa: E402
import keywords  # noqa: E402
import roster  # noqa: E402

S = {**roster.DEFAULTS, "portals": ["a", "b"], "widen": [{}, {"jobage_days": 30}]}
NOW = dt.datetime(2026, 11, 25, 12, 0, 0)


def ts(days_ago: float) -> str:
    return (NOW - dt.timedelta(days=days_ago)).isoformat(timespec="seconds")


class RosterCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = jobsdb.connect(Path(self.tmp.name) / "jobs.db")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def kw(self, q, fam="f", w=5):
        self.con.execute("INSERT INTO keywords(query, family, lang, weight, source, active, updated, track) "
                         "VALUES (?,?,?,?,'t',1,'',?)", (q, fam, "fr", w, "parttime"))

    def run_(self, q, new, days_ago, n=2):
        for _ in range(n):
            self.con.execute("INSERT INTO search_runs(ts, portal, query, found, new, error) VALUES (?,?,?,?,?,'')",
                             (ts(days_ago), "a", q, 10, new))

    def post(self, q, stage, i):
        self.con.execute("INSERT INTO postings(key, company, title, query, stage, track, first_seen) "
                         "VALUES (?,?,?,?,?,'parttime',?)", (f"k{i}", "c", "t", q, stage, ts(1)))

    def states(self):
        return {d["query"]: d["state"] for d in roster.table(self.con, "parttime", S, NOW)}

    def test_states(self):
        for q in ("fresh", "cool", "noisy", "dead", "good", "old_dead"):
            self.kw(q)
        self.run_("cool", 3, 5); self.run_("cool", 0, 1); self.run_("cool", 0, 0.5)
        self.run_("noisy", 45, 1)
        for d in (1, 2, 3, 4):
            self.run_("dead", 0, d)
            self.run_("old_dead", 0, 30 + d)
        self.run_("good", 5, 1)
        for i in range(3):
            self.post("good", "fit", i)
        st = self.states()
        self.assertEqual(st, {"fresh": "ready", "cool": "cooling", "noisy": "noise", "dead": "dead",
                              "good": "ready", "old_dead": "ready"})

    def test_productive_query_outranks_noise(self):
        self.kw("good"); self.kw("meh")
        self.run_("good", 4, 1); self.run_("meh", 30, 1)
        self.post("good", "applied", 1); self.post("good", "fit", 2)
        rows = roster.table(self.con, "parttime", S, NOW)
        self.assertEqual(rows[0]["query"], "good")

    def test_pick_caps_each_family(self):
        rows = [{"query": f"a{i}", "family": "A", "state": "ready"} for i in range(10)] + \
               [{"query": f"b{i}", "family": "B", "state": "ready"} for i in range(3)]
        got = roster.pick(rows, 10, set())
        self.assertEqual(got[:4], ["a0", "a1", "b0", "b1"])
        self.assertEqual(len(got), 10)  # cap lifts to fill the batch
        self.assertNotIn("a0", roster.pick(rows, 10, {"a0"}))
        self.assertEqual(roster.pick([{"query": "c", "family": "A", "state": "cooling"}], 5, set()), [])
        self.assertEqual(roster.pick([{"query": "c", "family": "A", "state": "cooling"}], 5, set(), True), ["c"])

    def test_hunt_stops_at_target_and_widens_when_dry(self):
        for i in range(6):
            self.kw(f"q{i}", fam=f"f{i}")
        self.con.commit()
        calls = []

        def searcher(qs, ov):
            calls.append((list(qs), dict(ov)))
            if len(calls) >= 2:  # first round dry, second finds fits
                for j, q in enumerate(qs):
                    self.post(q, "fit", 100 * len(calls) + j)
                self.con.commit()

        db, real_connect = Path(self.tmp.name) / "jobs.db", jobsdb.connect
        with mock.patch.object(roster, "settings", return_value={**S, "batch": 3}), \
                mock.patch.object(roster.jobsdb, "connect", lambda *a: real_connect(db)), \
                mock.patch.object(roster.jobsdb, "now", return_value=ts(2)), redirect_stdout(io.StringIO()):
            fits = roster.hunt("parttime", target=3, searcher=searcher, ranker=lambda: [])
        self.assertEqual(fits, 3)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][1], {})
        self.assertEqual(calls[1][1], {"jobage_days": 30})  # empty round -> next widen step

    def test_grid_expands_roles_by_mods(self):
        fam = {"fr": ["x"], "grid": {"fr": {"roles": ["a", "b"], "mods": ["m1", "m2"]}, "en": {"roles": ["c"]}}}
        self.assertEqual(keywords.family_queries(fam),
                         [("fr", "x"), ("fr", "a m1"), ("fr", "a m2"), ("fr", "b m1"), ("fr", "b m2"), ("en", "c")])


if __name__ == "__main__":
    unittest.main()

"""Self-improving loop (tools/learn.py), the config gate it feeds, and the release guard. Synthetic data only."""
from __future__ import annotations

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import jobsdb  # noqa: E402
import learn  # noqa: E402
import release_check  # noqa: E402
import token_report  # noqa: E402
import tracks  # noqa: E402
from tracks import common  # noqa: E402


class LearnCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        cfg = {"track": {"name": "internship", "module": "internship"}, "limits": {"exclude": []},
               "families": [{"en": ["embedded intern"], "fr": ["stage embarque"]}]}
        (self.tmp / "internship.json").write_text(json.dumps(cfg), encoding="utf-8")
        for p in (mock.patch.object(tracks, "CONFIG_DIR", self.tmp), mock.patch.object(learn, "OUT_DIR", self.tmp),
                  mock.patch.object(token_report, "per_track", lambda since="": {"internship": 1_000_000})):
            p.start()
            self.addCleanup(p.stop)
        self.con = jobsdb.connect(self.tmp / "j.db")
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.addCleanup(self.con.close)
        n = 0
        rows = [("Glassblower assistant", "discarded", "skipped: glassblower trade, not engineering")] * 4 + \
               [("Quokka keeper trainee", "discarded", "skipped: needs an animal-care diploma")] * 3 + \
               [("Firmware intern", "applied", ""), ("Glassblower test bench intern", "fit", ""),
                ("Quokka telemetry intern", "applied", "")]
        for title, stage, reason in rows:
            n += 1
            jobsdb.upsert(self.con, company=f"Co{n}", title=title, url=f"https://x.example/{n}", track="internship")
            self.con.execute("UPDATE postings SET stage=?, reason=?, score=60 WHERE url=?",
                             (stage, reason, f"https://x.example/{n}"))
        self.con.commit()

    def run_learn(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = learn.main(self.con, "internship", list(args))
        return rc, out.getvalue()

    def cfg(self):
        return json.loads((self.tmp / "internship.json").read_text(encoding="utf-8"))


class Rules(LearnCase):
    def test_causal_term_becomes_an_active_rule(self):
        self.run_learn()
        rx = [r["rx"] for r in self.cfg().get("learned", [])]
        self.assertIn(r"\bglassblower\b", rx)
        # the waiting fit with that word is discarded with the rule id
        st = self.con.execute("SELECT stage, reason FROM postings WHERE title LIKE 'Glassblower test%'").fetchone()
        self.assertEqual(st["stage"], "discarded")
        self.assertIn("learned#", st["reason"])

    def test_term_on_a_sent_posting_is_never_a_rule(self):
        self.run_learn()  # "quokka" is in an applied title: back-test fails
        rx = [r["rx"] for r in self.cfg().get("learned", [])]
        self.assertNotIn(r"\bquokka\b", rx)

    def test_dry_run_changes_nothing(self):
        before = self.cfg()
        _, out = self.run_learn("--dry-run")
        self.assertIn("would add rule", out)
        self.assertEqual(self.cfg(), before)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM learned").fetchone()[0], 0)

    def test_revert_restores_config_and_fits(self):
        self.run_learn()
        lid = self.con.execute("SELECT id FROM learned WHERE status='active' AND kind='title_rule'").fetchone()[0]
        rc, _ = self.run_learn("--revert", str(lid))
        self.assertEqual(rc, 0)
        self.assertNotIn(lid, [r["id"] for r in self.cfg().get("learned", [])])
        st = self.con.execute("SELECT stage FROM postings WHERE title LIKE 'Glassblower test%'").fetchone()[0]
        self.assertEqual(st, "fit")
        self.assertTrue((self.tmp / "internship.changelog.md").exists())

    def test_rule_is_enforced_by_the_config_gate(self):
        self.run_learn()
        common._LIMITS.clear()
        with mock.patch.object(common, "ROOT", self.tmp.parent.parent), \
                mock.patch.object(common, "track_config", lambda t: self.cfg()):
            self.assertIn("learned#", common.config_gate("internship", "Glassblower apprentice", ""))
            self.assertEqual(common.config_gate("internship", "Firmware intern", ""), "")

    def test_metrics_and_maturity_recorded(self):
        self.run_learn()
        m = self.con.execute("SELECT tokens, sent FROM track_metrics").fetchone()
        self.assertEqual((m["tokens"], m["sent"]), (1_000_000, 2))
        self.assertEqual(self.cfg()["track"]["maturity"], "new")
        self.assertTrue((self.tmp / "internship.recipe.md").exists())


class Threshold(LearnCase):
    def test_raises_only_when_nothing_sent_below(self):
        for i in range(8):
            jobsdb.upsert(self.con, company=f"Low{i}", title=f"Widget role {i}", url=f"https://y.example/{i}",
                          track="internship")
            self.con.execute("UPDATE postings SET stage='discarded', reason='skipped: weak fit', score=52 WHERE url=?",
                             (f"https://y.example/{i}",))
        self.con.commit()
        base = tracks.get("internship").DEFAULT_MIN
        self.assertIsNotNone(learn.calibrate(self.con, "internship", base))
        self.con.execute("UPDATE postings SET stage='applied' WHERE url='https://y.example/0'")
        self.assertIsNone(learn.calibrate(self.con, "internship", base))


class ConfigGate(unittest.TestCase):
    def test_user_exclude_title_only(self):
        cfg = {"limits": {"exclude": [{"rx": r"\bnight shift\b", "why": "no nights", "where": "title"}]}}
        with mock.patch.object(common, "track_config", lambda t: cfg):
            self.assertEqual(common.config_gate("x", "Night shift operator", ""), "no nights")
            self.assertEqual(common.config_gate("x", "Operator", "night shift sometimes"), "")

    def test_bad_regex_is_ignored(self):
        with mock.patch.object(common, "track_config", lambda t: {"learned": [{"rx": "(", "why": "x"}]}):
            self.assertEqual(common.config_gate("x", "Anything", ""), "")


class ReleaseCheck(unittest.TestCase):
    def test_user_layer_paths(self):
        self.assertTrue(release_check.in_user_layer("config/tracks/internship.json"))
        self.assertTrue(release_check.in_user_layer("user/tracks/internship.json"))
        self.assertTrue(release_check.in_user_layer("data/jobs.db"))
        self.assertFalse(release_check.in_user_layer("tools/learn.py"))
        self.assertFalse(release_check.in_user_layer("trackers/README.md"))

    def test_scan_flags_personal_values_and_addresses_but_not_examples(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))
        (tmp / "a.md").write_text("Contact Zorblat at zorblat99" + "@mailbox.io or +33 6 41" + " 27 93 58\n"
                                  + "jane@example.com is fine\n", encoding="utf-8")
        with mock.patch.object(release_check, "ROOT", tmp):
            hits = release_check.scan(["a.md"], [("name", "Zorblat")])
        kinds = sorted(k for _, k in hits["a.md"])
        self.assertEqual(kinds, ["email", "personal:name", "phone"])
        self.assertTrue(all(i == 1 for i, _ in hits["a.md"]))


if __name__ == "__main__":
    unittest.main()

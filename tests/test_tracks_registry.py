"""Track registry (tools/tracks/__init__.py): discovery from config headers, pause/resume, role types, contact."""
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
import pipeline  # noqa: E402
import tracker  # noqa: E402
import tracks  # noqa: E402


class Discovery(unittest.TestCase):
    def test_every_config_is_a_registered_track(self):
        on_disk = sorted(f.stem for f in tracks.CONFIG_DIR.glob("*.json"))
        self.assertEqual(sorted(tracks.names()), on_disk)

    def test_header_defaults_for_an_old_config(self):
        h = tracks.header({}, "x")
        self.assertEqual((h["kind"], h["module"], h["status"], h["role_type"]), ("postings", "x", "active", "x"))

    def test_bad_kind_is_refused(self):
        with self.assertRaises(SystemExit):
            tracks.header({"track": {"kind": "spam"}}, "x")

    def test_every_module_has_the_contract(self):
        for n in tracks.names():
            m = tracks.get(n)
            for attr in ("DEFAULT_MIN", "TITLE_ONLY_SLACK", "decide"):
                self.assertTrue(hasattr(m, attr), f"{n} lacks {attr}")

    def test_role_types_reach_the_tracker(self):
        for rt in tracks.role_types():
            self.assertIn(rt, tracker.ROLE_TYPES | tracker.track_role_types())


class PauseResume(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copy(tracks.CONFIG_DIR / "parttime.json", self.tmp / "parttime.json")
        self.p = mock.patch.object(tracks, "CONFIG_DIR", self.tmp)
        self.p.start()
        self.saved = {n: tracks.META[n]["status"] for n in ("parttime", "internship")}
        tracks.META["parttime"]["status"] = tracks.META["internship"]["status"] = "active"  # independent of the user's live state

    def tearDown(self):
        self.p.stop()
        for n, st in self.saved.items():
            tracks.META[n]["status"] = st
        shutil.rmtree(self.tmp)

    def test_pause_leaves_other_tracks_active(self):
        with redirect_stdout(io.StringIO()):
            pipeline.track_cmd(["pause", "parttime"])
        self.assertNotIn("parttime", tracks.names(active_only=True))
        self.assertIn("internship", tracks.names(active_only=True))
        self.assertEqual(json.loads((self.tmp / "parttime.json").read_text(encoding="utf-8"))["track"]["status"],
                         "paused")
        with redirect_stdout(io.StringIO()):
            pipeline.track_cmd(["resume", "parttime"])
        self.assertIn("parttime", tracks.names(active_only=True))


class Contact(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.con = jobsdb.connect(Path(self.tmp) / "j.db")
        jobsdb.upsert(self.con, company="Acme", title="Acme (company)", url="https://acme.example", track="internship")
        self.con.commit()
        self.pid = self.con.execute("SELECT id FROM postings").fetchone()[0]

    def tearDown(self):
        self.con.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_contact(self, email, source):
        with redirect_stdout(io.StringIO()):
            return pipeline.contact(self.con, self.pid, email, source)

    def test_published_address_is_stored(self):
        self.assertEqual(self.run_contact("Jobs@Acme.example", "https://acme.example/contact"), 0)
        r = self.con.execute("SELECT contact_email, contact_source FROM postings").fetchone()
        self.assertEqual(tuple(r), ("jobs@acme.example", "https://acme.example/contact"))

    def test_no_source_is_refused(self):
        self.assertEqual(self.run_contact("jobs@acme.example", ""), 1)

    def test_not_an_address_is_refused(self):
        self.assertEqual(self.run_contact("acme.example", "https://acme.example"), 1)


if __name__ == "__main__":
    unittest.main()

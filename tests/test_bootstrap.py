"""tools/bootstrap.py and user.example/: a fresh clone can check itself and runs on the example layer."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))


def _run(args, user_dir):
    env = dict(os.environ, AIJOB_USER_DIR=str(user_dir), PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, str(REPO / "tools" / "bootstrap.py"), *args], cwd=REPO, env=env,
                          capture_output=True, text=True, encoding="utf-8", timeout=60)


class Doctor(unittest.TestCase):
    def test_empty_user_dir_reports_profile_todo(self):
        with tempfile.TemporaryDirectory() as d:
            r = _run(["doctor"], Path(d) / "user")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"(?m)^todo profile\s+python tools/bootstrap\.py init")
        for line in r.stdout.strip().splitlines()[:-1]:
            self.assertRegex(line, r"^(ok|todo|info) ")

    def test_help(self):
        with tempfile.TemporaryDirectory() as d:
            r = _run(["--help"], Path(d) / "user")
        self.assertEqual(r.returncode, 0)
        self.assertIn("doctor", r.stdout)


class ExampleLayer(unittest.TestCase):
    EX = REPO / "user.example"

    def test_files_parse(self):
        for f in ("profile.json", "rules.json"):
            json.loads((self.EX / f).read_text(encoding="utf-8"))
        self.assertTrue((self.EX / "CLAUDE.md").exists())
        self.assertTrue(list((self.EX / "tracks").glob("*.json")))

    def test_example_profile_is_valid(self):
        import user_profile
        d = json.loads((self.EX / "profile.json").read_text(encoding="utf-8"))
        self.assertEqual(user_profile.validate(d), [])

    def test_example_tracks_have_headers(self):
        import tracks
        for f in (self.EX / "tracks").glob("*.json"):
            tracks.header(json.loads(f.read_text(encoding="utf-8")), f.stem)

    def test_no_personal_values(self):
        import release_check
        values = [v for _, v in release_check.personal_values() if len(v) > 5]
        for f in self.EX.rglob("*"):
            if f.is_file():
                text = f.read_text(encoding="utf-8")
                for v in values:
                    self.assertNotIn(v, text, f.name)


if __name__ == "__main__":
    unittest.main()

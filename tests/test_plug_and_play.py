"""A second user's clone works without the first user's data: migration, rules, tracks, privacy scan, part-time
variants and outreach text. Synthetic data only (public repo)."""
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

import bootstrap  # noqa: E402
import keywords  # noqa: E402
import parttime_cv  # noqa: E402
import paths  # noqa: E402
import release_check  # noqa: E402
import startup_outreach  # noqa: E402
import tracks  # noqa: E402
import user_profile  # noqa: E402

PROFILE_MD = """---
framework_version: 2.0.0
---
# Candidate Profile

## Identity
- **Name:** Sam Example
- **Phone:** +33 6 12 34 56 78
- **Email:** sam@example.com
- **GitHub:** none

## Technical Skills
- Python, embedded C
"""


class UserLayerCase(unittest.TestCase):
    """A temporary user/ folder: paths.USER, PROFILE, RULES point into it."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        user = self.tmp / "user"
        for name, val in (("USER", user), ("PROFILE", user / "profile.json"), ("RULES", user / "rules.json")):
            p = mock.patch.object(paths, name, val)
            p.start()
            self.addCleanup(p.stop)
        user_profile._CACHE["mtime"] = None
        self.addCleanup(user_profile._CACHE.__setitem__, "mtime", None)


class Migrate(UserLayerCase):
    def test_phone_keeps_its_spaces_and_none_is_empty(self):
        md = self.tmp / "01-candidate-profile.md"
        md.write_text(PROFILE_MD, encoding="utf-8")
        legacy = {"contact": self.tmp / "missing.json", "profile_md": md, "modules": self.tmp / "missing2.json",
                  "screening": self.tmp / "missing3.md"}
        with mock.patch.dict(paths.LEGACY, legacy), mock.patch.object(user_profile, "_cv_blocks", lambda: {}), \
                mock.patch.object(user_profile, "import_guides", lambda d, force=False: []):
            user_profile.migrate()
        d = json.loads(paths.PROFILE.read_text(encoding="utf-8"))
        self.assertEqual(d["contact"]["phone"], "+33 6 12 34 56 78")
        self.assertEqual(d["contact"]["github"], "")
        self.assertEqual(d["contact"]["email"], "sam@example.com")


class Rules(UserLayerCase):
    def test_unclaimed_comes_from_the_users_profile_not_the_example(self):
        paths.USER.mkdir(parents=True)
        paths.PROFILE.write_text(json.dumps({"never_claim": ["Rust", "ISO 26262"]}), encoding="utf-8")
        shutil.copy(paths.EXAMPLE / "rules.json", paths.RULES)
        bootstrap.sync_unclaimed()
        un = json.loads(paths.RULES.read_text(encoding="utf-8"))["unclaimed"]
        self.assertEqual(un, [r"\brust\b", r"\biso\ 26262\b"])

    def test_empty_never_claim_gives_empty_list(self):
        paths.USER.mkdir(parents=True)
        paths.PROFILE.write_text(json.dumps({"never_claim": []}), encoding="utf-8")
        shutil.copy(paths.EXAMPLE / "rules.json", paths.RULES)
        bootstrap.sync_unclaimed()
        self.assertEqual(json.loads(paths.RULES.read_text(encoding="utf-8"))["unclaimed"], [])


class Tracks(unittest.TestCase):
    def test_unfilled_template_refuses_to_search(self):
        cfg = {"location": "<country or city>", "families": [{"name": "<field>", "en": ["<field> intern"]}]}
        with mock.patch.object(tracks, "config", lambda name: cfg):
            self.assertEqual(tracks.placeholders("x"), ["<country or city>", "<field>"])
            with self.assertRaises(SystemExit) as e:
                keywords.build(None, "x")
        self.assertIn("placeholders", str(e.exception))

    def test_filled_track_has_no_placeholders(self):
        self.assertEqual(tracks.placeholders("internship"), [])

    def test_default_is_internship_else_first_active(self):
        meta = {"parttime": {"status": "active"}, "internship": {"status": "paused"}, "remote": {"status": "active"}}
        with mock.patch.object(tracks, "META", meta):
            self.assertEqual(tracks._default(), "parttime")
        meta["internship"]["status"] = "active"
        with mock.patch.object(tracks, "META", meta):
            self.assertEqual(tracks._default(), "internship")


class ReleaseCheck(unittest.TestCase):
    def test_private_terms_are_found_as_whole_words(self):
        f = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, f, True)
        (f / "a.md").write_text("Intern at Examplecorp Labs\nexamplecorpus is fine\n", encoding="utf-8")
        with mock.patch.object(release_check, "ROOT", f):
            hits = release_check.scan(["a.md"], [("term", "Examplecorp")])
        self.assertEqual(hits, {"a.md": [(1, "personal:term")]})


class PartTimeVariants(UserLayerCase):
    OLD = '''import json
V={
 'caisse':dict(head="Cashier", skills=["Till"], qual=["Punctual"], prof="Shop work.", order=[0]),
 'hotel':dict(lang='en', head="Receptionist", skills=["Check-in"], qual=["Calm"], prof="Desk.",
   hotel_order=[0], g20_order=[0]),
}
INNSPARK={'title':'Intern - Exampleco','dates':'2024','sub':'4 months','bullets':['Firmware.']}
TECH_PROJECTS={'bot':{'title':'Robot','dates':'2025','sub':'School','bullets':['C++.']}}
EN_PROFILE_START="Student. "
def hotel_sections(c,v):
    pick=lambda key: key
    hotel,shop,other=pick('Hotel'),pick('Shop'),pick('Tutor')
raise SystemExit("this file must never run")
'''

    def test_import_legacy_reads_the_tables_without_running_the_file(self):
        src = self.tmp / "old.py"
        src.write_text(self.OLD, encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            parttime_cv.import_legacy(str(src))
        d = json.loads((paths.USER / "parttime_cv.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(d["variants"]), ["caisse", "hotel"])
        self.assertEqual(d["hotel_layout"]["hotel"], "Hotel")
        self.assertEqual(d["hotel_layout"]["main"], "Shop")
        self.assertEqual(d["tech_experience"]["title"], "Intern - Exampleco")
        self.assertEqual(d["en_profile_start"], "Student. ")

    def test_example_variants_file_is_complete(self):
        d = json.loads((paths.EXAMPLE / "parttime_cv.json").read_text(encoding="utf-8"))
        for k, v in d["variants"].items():
            for key in ("head", "skills", "qual", "prof"):
                self.assertIn(key, v, k)
            for p in v.get("projects", []):
                self.assertIn(p, d["tech_projects"], k)


class OutreachSkills(unittest.TestCase):
    def test_default_paragraph_claims_no_experience(self):
        with mock.patch.object(user_profile, "get", lambda key, default=None: default):
            for tier in ("hardware", "software", "general"):
                text = startup_outreach.skills(tier)
                self.assertNotRegex(text, r"\bI (wrote|built|designed|worked)\b|internship at", tier)

    def test_profile_paragraph_wins(self):
        with mock.patch.object(user_profile, "get",
                               lambda key, default=None: "My own words." if key == "pitch.en.skills.software" else default):
            self.assertEqual(startup_outreach.skills("software"), "My own words.")


class TestsUseTheFixtureUserLayer(unittest.TestCase):
    def test_user_dir_is_the_fixture(self):
        import os
        if os.environ.get("AIJOB_TEST_REAL_USER"):
            self.skipTest("AIJOB_TEST_REAL_USER set")
        self.assertEqual(Path(os.environ["AIJOB_USER_DIR"]), REPO / "tests" / "fixtures" / "user_layer")
        self.assertEqual(set(tracks.names()), {"internship", "parttime", "remote", "startups"})


if __name__ == "__main__":
    unittest.main()


class NoControlCharacters(unittest.TestCase):
    """A regex written as "\b" in a non-raw string becomes a backspace character and silently never matches."""

    def test_sources_and_configs_have_no_control_characters(self):
        bad = []
        for top in ("tools", "config", "user.example", "tests"):
            for f in (REPO / top).rglob("*"):
                if f.suffix not in (".py", ".json", ".js") or "__pycache__" in f.parts or "node_modules" in f.parts:
                    continue
                text = f.read_text(encoding="utf-8", errors="replace")
                if any(ord(c) < 32 and c not in "\n\r\t" for c in text):
                    bad.append(str(f.relative_to(REPO)))
        self.assertEqual(bad, [])

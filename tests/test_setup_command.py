"""Guards for the /setup command spec (the spec IS the implementation).

/setup builds the user's single profile in the gitignored user layer: every track, document and form answer reads
user/profile.json, so the spec must write there (through tools/user_profile.py, which validates on save) and never
into tracked skill files. Documents fill the name and contact block from the profile on every build, so there is no
placeholder-replacement step any more.
"""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
COMMAND = REPO / ".claude" / "commands" / "setup.md"
SKILL_DIR = REPO / ".claude" / "skills" / "job-application-assistant"


def _sections(text: str) -> dict[str, str]:
    """Split a command spec into {heading: body} by '## ' headers."""
    parts = text.split("\n## ")
    result = {}
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        result[heading.strip()] = body
    return result


def _substeps(step_body: str) -> dict[str, str]:
    """Split a step body into {'### N. ...' heading: body}."""
    parts = step_body.split("\n### ")
    result = {}
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        result[heading.strip()] = body
    return result


class SetupWritesTheSingleProfile(unittest.TestCase):
    def setUp(self):
        self.text = COMMAND.read_text(encoding="utf-8")
        self.sections = _sections(self.text)
        self.step3 = self.sections["Step 3: Generate Profile Files"]

    def test_step0_initialises_the_user_layer_first(self):
        step0 = self.sections["Step 0: Prepare and Choose Path"]
        self.assertIn("python tools/bootstrap.py init", step0)
        self.assertLess(step0.index("bootstrap.py init"), step0.index("git remote get-url origin"))

    def test_step3_targets_only_the_user_layer(self):
        targets = re.findall(r"^###\s+\d+\.\s+\w+\s+`([^`]+)`", self.step3, re.MULTILINE)
        self.assertEqual(targets, ["user/profile.json", "user/rules.json", "user/CLAUDE.md", "user/tracks/<name>.json"])

    def test_profile_writes_go_through_user_profile(self):
        body = _substeps(self.step3)["1. Write `user/profile.json`"]
        for cmd in ("user_profile.py set", "user_profile.py add", "user_profile.py guide", "user_profile.py validate"):
            self.assertIn(cmd, body)

    def test_no_step_edits_tracked_skill_files(self):
        self.assertNotRegex(self.step3, r"\d\d-[a-z-]+\.md")
        self.assertNotIn("[PLACEHOLDER]", self.text)
        self.assertNotIn("/scrape", self.text)
        self.assertNotIn("search-queries.md", self.text)

    def test_tracks_come_from_new_track(self):
        self.assertIn("/new-track", self.step3)

    def test_step4_runs_doctor(self):
        self.assertIn("python tools/bootstrap.py doctor", self.sections["Step 4: Confirm & Next Steps"])

    def test_never_asks_for_or_types_a_password(self):
        self.assertIn("! python tools/portal_login.py set-default", self.step3)
        self.assertIn("never ask for it", self.step3)


class SetupPathAWritesIntoSectionsTheShippedFilesHave(unittest.TestCase):
    """The behavior-guide bullet must name headings the default guide really has (a reader cannot match a
    heading that does not exist, so the 'add only to these sections' rule would point at nothing)."""

    def test_behavioral_profile_bullet_names_real_headings(self):
        text = COMMAND.read_text(encoding="utf-8")
        bullet = next(line for line in text.splitlines() if line.startswith("- **`guides.behavior`:**"))
        quoted = re.findall(r'"([^"]+)"', bullet)
        self.assertTrue(quoted, "the guides.behavior bullet must name its target sections")
        headings = {
            line[3:].strip()
            for line in (SKILL_DIR / "02-behavioral-profile.md").read_text(encoding="utf-8").splitlines()
            if line.startswith("## ")
        }
        for name in quoted:
            with self.subTest(section=name):
                self.assertIn(name, headings, f"02-behavioral-profile.md has no '## {name}' heading")


class SetupPathAProjectsIngestion(unittest.TestCase):
    """Guards for /setup Path A document ingestion of documents/projects/."""

    def setUp(self):
        self.text = COMMAND.read_text(encoding="utf-8")
        self.sections = _sections(self.text)

    def test_step0_scan_includes_projects(self):
        self.assertIn("projects/", self.sections["Step 0: Prepare and Choose Path"])

    def test_step_a1_inventory_includes_projects(self):
        self.assertIn("**projects/**:", self.text)

    def test_step_a3_parsing_includes_projects_spec(self):
        self.assertIn("`projects/` documents:", self.text)
        self.assertIn("measurable outcomes", self.text)

    def test_step_a5_and_a6_map_to_independent_projects(self):
        self.assertIn("## Independent Projects", self.text)
        self.assertIn("New independent project:", self.text)
        self.assertIn("`notes.projects`", self.text)


if __name__ == "__main__":
    unittest.main()

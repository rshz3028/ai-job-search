"""tools/ats: per-ATS folders feed portal_login presets and the quirks lookup."""
import json
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import ats  # noqa: E402


class AtsFolders(unittest.TestCase):
    def test_every_folder_has_valid_login_json(self):
        for n in ats.names():
            f = ats.DIR / n / "login.json"
            if f.exists():
                d = json.loads(f.read_text(encoding="utf-8"))
                self.assertIn("match", d, n)
                self.assertIsInstance(d.get("presets", {}), dict, n)

    def test_portal_login_presets_come_from_the_folders(self):
        import portal_login
        for name in ("generic", "workday", "successfactors", "talentsoft", "icims_linkedin"):
            self.assertIn(name, portal_login.PRESETS)
        self.assertIn("data-automation-id", portal_login.PRESETS["workday"]["user"])
        self.assertNotIn("_notes", portal_login.PRESETS["workday"])

    def test_for_url(self):
        self.assertEqual(ats.for_url("https://renault.wd3.myworkdayjobs.com/fr-FR/x/job/1"), "workday")
        self.assertEqual(ats.for_url("https://career5.successfactors.eu/sfcareer/x"), "successfactors")
        self.assertEqual(ats.for_url("https://www.hellowork.com/fr-fr/emplois/1.html"), "hellowork")
        self.assertIsNone(ats.for_url("https://example.org/careers/1"))

    def test_quirks_names_the_ats_or_says_unknown(self):
        self.assertIn("Workday", ats.quirks("workday"))
        self.assertIn("unknown ATS", ats.quirks("https://example.org/careers/1"))

    def test_no_personal_contact_in_tracked_quirks(self):
        import release_check
        values = [v for _, v in release_check.personal_values() if len(v) > 5]
        for n in ats.names():
            q = ats.DIR / n / "quirks.md"
            if q.exists():
                text = q.read_text(encoding="utf-8")
                for v in values:
                    self.assertNotIn(v, text, f"{n}/quirks.md")


if __name__ == "__main__":
    unittest.main()

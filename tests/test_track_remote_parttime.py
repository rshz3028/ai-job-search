"""Track remote_parttime (user config over tools/tracks/rules.py): loose remote part-time fit across job kinds."""
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import tracks  # noqa: E402
from tracks import rules  # noqa: E402

CFG = tracks.CONFIG_DIR / "remote_parttime.json"


class NoHistory:
    def find(self, *a):
        return None


def row(title):
    return {"title": title, "company": "Example Co", "portal": "remotive", "url": "https://example.test/j/1",
            "stage": "found", "id": 1}


@unittest.skipUnless(CFG.exists(), "user track config not present (gitignored user layer)")
class RemotePartTime(unittest.TestCase):
    def setUp(self):
        self.t = rules.bind("remote_parttime")

    def judge(self, title, desc):
        return self.t.decide(row(title), desc, NoHistory(), self.t.DEFAULT_MIN)

    def test_ai_training_passes_and_freelance_is_flagged(self):
        stage, score, hits, flags, _ = self.judge(
            "AI Trainer - Python (Part-time)",
            "Fully remote, worldwide. Evaluate LLM answers to Python coding prompts. Flexible hours, 10-20 hours per "
            "week. Independent contractor, paid per hour. Fluent English required.")
        self.assertEqual(stage, "fit")
        self.assertIn("freelance: decide later", flags)

    def test_hardware_freelance_passes(self):
        stage, *_ = self.judge("Freelance PCB Designer",
                               "Remote. KiCad schematic and PCB layout for small electronics boards. Part-time.")
        self.assertEqual(stage, "fit")

    def test_hybrid_discarded(self):
        stage, *_, why = self.judge("Part-time Python Developer",
                                    "Hybrid role: 2 days per week in office. On-site meetings in Berlin office.")
        self.assertEqual(stage, "discarded")
        self.assertIn("not fully remote", why)

    def test_country_locked_discarded(self):
        stage, *_, why = self.judge("Remote QA Tester", "Remote (US only). Must be located in the United States.")
        self.assertEqual(stage, "discarded")
        self.assertIn("country-locked", why)

    def test_sales_accepted_teaching_discarded(self):
        self.assertEqual(self.judge("Remote Sales Representative", "Commission only, part-time, English.")[0], "fit")
        self.assertEqual(self.judge("Online English Teacher", "Part-time, remote.")[0], "discarded")

    def test_off_stack_low_fit(self):
        stage, *_ = self.judge("Developer",
                               "Remote contract. React, TypeScript, Node.js frontend, Angular. PHP backend.")
        self.assertEqual(stage, "discarded")


if __name__ == "__main__":
    unittest.main()

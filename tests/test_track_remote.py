"""Track remote: fully remote junior software development. Synthetic rows only (public repo)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import tracks  # noqa: E402
from tracks import remote  # noqa: E402


class NoHits:
    def find(self, company, title, url=""):
        return None


def row(title, location="France"):
    return {"company": "Examplesoft", "title": title, "url": "https://example.test/job/1", "location": location}


GOOD = ("We are a remote-first company. Fully remote, work from anywhere in Europe. Junior Python developer to build "
        "data pipelines and LLM agents. Python, Linux, Git, Docker, SQL, pytest. English is our working language.")


class Decide(unittest.TestCase):
    def run_one(self, title, desc, location="France"):
        return remote.decide(row(title, location), desc, NoHits(), remote.DEFAULT_MIN)

    def test_clear_pass(self):
        stage, s, hits, _, _ = self.run_one("Junior Python Developer", GOOD)
        self.assertEqual(stage, "fit")
        self.assertIn("PYTHON", hits)

    def test_senior_title_is_excluded(self):
        stage, *_, reason = self.run_one("Senior Python Developer", GOOD)
        self.assertEqual(stage, "discarded")
        self.assertIn("not junior", reason)

    def test_hybrid_is_a_deal_breaker(self):
        desc = "Junior Python developer. Hybrid role: 3 days per week in the office in Lyon. Python, Linux, Git."
        stage, *_, reason = self.run_one("Junior Python Developer", desc, "Lyon, France")
        self.assertEqual((stage, reason), ("discarded", "deal-breaker: hybrid/on-site"))

    def test_country_locked_remote_is_refused(self):
        desc = "Fully remote junior Python engineer. Candidates must be located in the United States. Python, SQL."
        stage, *_, reason = self.run_one("Junior Python Engineer", desc, "United States (Remote)")
        self.assertEqual(reason, "deal-breaker: remote locked to another country")

    def test_years_and_internship_and_clearance(self):
        desc = "Fully remote. 5+ years of experience in software. Python."
        self.assertIn("years required", self.run_one("Python Developer", desc)[-1])
        self.assertIn("internship", self.run_one("Software Engineering Intern", GOOD)[-1])
        self.assertIn("clearance", self.run_one("Junior Software Engineer", GOOD + " Security clearance required.")[-1])

    def test_js_only_stack_is_low_fit(self):
        desc = ("Fully remote junior frontend developer: React, TypeScript, Next.js, Node.js, Vue.js. JavaScript "
                "everywhere, React Native for mobile, Swift for iOS.")
        stage, s, *_ = self.run_one("Junior Frontend Developer", desc)
        self.assertEqual(stage, "discarded")

    def test_registered_with_its_own_role_type(self):
        self.assertEqual(tracks.meta("remote")["role_type"], "remote_dev")


if __name__ == "__main__":
    unittest.main()

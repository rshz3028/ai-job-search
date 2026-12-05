"""tools/submit.py + tools/ats/_form.py: dispatch to an ATS submitter, answers only from the profile, never guessed."""
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import submit  # noqa: E402
from ats import _form  # noqa: E402

TABLE = [
    "| Field | Answer |",
    "|---|---|",
    "| First name / Prénom | Alex |",
    "| Date of birth / Date de naissance | 01/01/2000 |",
    "| Work authorization in France | Yes |",
    "| Nationality | Testland |",
]


class Answers(unittest.TestCase):
    def setUp(self):
        self.a = _form.parse_answers(TABLE)

    def test_table_rows_split_on_slash_and_skip_headers(self):
        self.assertEqual(self.a["prenom"], "Alex")
        self.assertEqual(self.a["date of birth"], "01/01/2000")
        self.assertNotIn("field", self.a)

    def test_match_exact_contained_and_unknown(self):
        self.assertEqual(_form.match("Prénom *", self.a), "Alex")
        self.assertEqual(_form.match("Your date of birth (required)", self.a), "01/01/2000")
        self.assertIsNone(_form.match("Company name", self.a))
        self.assertIsNone(_form.match("Expected salary", self.a))
        self.assertIsNone(_form.match("", self.a))


class Dispatch(unittest.TestCase):
    def test_no_submitter_queues(self):
        self.assertTrue(submit.run("https://example.org/job/1", __file__).startswith("queued:no-submitter"))

    def test_missing_cv_queues_before_any_browser(self):
        with mock.patch.object(submit.ats, "for_url", return_value="greenhouse"):
            self.assertTrue(submit.run("https://x", "no/such.pdf").startswith("queued:missing-file"))

    def test_which_names_the_greenhouse_submitter(self):
        self.assertIn("scripted submitter", submit.which("https://job-boards.greenhouse.io/acme/jobs/1"))

    def test_every_submitter_exposes_fill(self):
        import ats
        for name in ats.names():
            mod = ats.submitter(name)
            if mod is not None:
                with self.subTest(ats=name):
                    self.assertTrue(callable(getattr(mod, "fill", None)))


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import inbox_triage as it  # noqa: E402

CASES = [
    ("Votre candidature", "Malheureusement, nous ne pouvons pas donner suite à votre candidature.", "REJECTION"),
    ("Your application to Valeo", "Unfortunately we have decided to move forward with other candidates.", "REJECTION"),
    ("Update on your application", "After careful review, you have not been selected for this position.", "REJECTION"),
    ("Entretien - Stage systèmes embarqués", "Nous souhaiterions vous convier à un entretien. Merci de nous indiquer vos disponibilités.", "ACTION-INTERVIEW"),
    ("Next steps", "We would like to invite you to an interview. Please book a slot via Calendly.", "ACTION-INTERVIEW"),
    ("Confirmation de candidature", "Nous avons bien reçu votre candidature et reviendrons vers vous.", "ACK"),
    ("Thank you for applying", "Thank you for your application. If your profile matches we will contact you for an interview.", "ACK"),
    ("Your verification code", "Your verification code is 482913. It expires in 10 minutes.", "ACTION-VERIFY"),
    ("Finalisez votre candidature", "Cliquez pour confirmer votre adresse e-mail.", "ACTION-VERIFY"),
    ("Technical test", "Please complete the coding challenge on HackerRank within 5 days.", "ACTION-QUESTION"),
    ("Question sur votre candidature", "Pourriez-vous nous transmettre votre convention de stage ?", "ACTION-QUESTION"),
    ("Weekly newsletter", "Top 10 tips for your career this week.", "?"),
]


class Classify(unittest.TestCase):
    def test_cases(self):
        for subj, body, want in CASES:
            with self.subTest(subj=subj):
                self.assertEqual(it.classify(subj, body)[0], want)

    def test_code_extracted(self):
        self.assertEqual(it.classify("Code", "Your verification code is 482913.")[1], "code 482913")

    def test_rejection_beats_interview_word(self):
        self.assertEqual(it.classify("Interview update", "Unfortunately we will not be moving forward after the interview.")[0],
                         "REJECTION")

    def test_bulk_mail_needs_explicit_signal(self):
        self.assertEqual(it.classify("Intérim · Serveur à Dijon", "Entretien rapide, vos disponibilités", bulk=True)[0], "OTHER")
        self.assertEqual(it.classify("Activate UPI today", "Activate your account now", bulk=True)[0], "OTHER")
        self.assertEqual(it.classify("Votre candidature", "Malheureusement nous ne pouvons pas donner suite.", bulk=True)[0],
                         "REJECTION")
        self.assertEqual(it.classify("Next steps", "We would like to invite you to an interview.", bulk=True)[0],
                         "ACTION-INTERVIEW")

    def test_query_excludes_noise(self):
        q = it.gmail_query(1700000000)
        self.assertIn("after:1700000000", q)
        self.assertIn("-in:sent", q)


if __name__ == "__main__":
    unittest.main()

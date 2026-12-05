"""Track startups (kind prospects): bridge from the outreach db, decide() gates, and the permit-gated email offer."""
from __future__ import annotations

import io
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import jobsdb  # noqa: E402
import startup_outreach  # noqa: E402
import tracks  # noqa: E402
from tracks import common, startups  # noqa: E402

CFG = {"limits": {"max_employees": 50, "location_rx": "paris|ile-de-france", "exclude": []},
       "offer": {"internship": True, "part_time": True, "short_contract": True,
                 "freelance_invoicing": False, "commission": False},
       "sectors": [{"name": "hardware", "weight": 30, "rx": "firmware|battery"},
                   {"name": "software", "weight": 15, "rx": "python"}]}


class NoHits:
    def find(self, company, title, url=""):
        return None


def row(company="Voltlet", location="Paris, France", email="hello@voltlet.example", note="team 6"):
    return {"company": company, "title": f"{company} (company)", "url": f"https://{company.lower()}.example",
            "location": location, "contact_email": email, "note": note}


class Decide(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(common, "track_config", lambda t: CFG)
        p.start()
        self.addCleanup(p.stop)
        q = mock.patch.object(startups, "track_config", lambda t: CFG)
        q.start()
        self.addCleanup(q.stop)

    def decide(self, r, desc):
        return startups.decide(r, desc, NoHits(), startups.DEFAULT_MIN)

    def test_small_paris_hardware_company_is_a_fit(self):
        st, score, hits, *_ = self.decide(row(), "battery firmware for e-bikes")
        self.assertEqual(st, "fit")
        self.assertIn("Paris", hits)
        self.assertGreaterEqual(score, 40)

    def test_defence_is_refused(self):
        self.assertEqual(self.decide(row(), "military drone firmware")[0], "discarded")

    def test_outside_target_area(self):
        st, *_, reason = self.decide(row(location="Berlin, Germany"), "battery firmware")
        self.assertEqual(st, "discarded")
        self.assertIn("outside the target area", reason)

    def test_big_team_and_no_address(self):
        self.assertIn("not a small company", self.decide(row(note="team 400"), "battery firmware")[4])
        self.assertEqual(self.decide(row(email=""), "battery firmware")[4], "no published address")

    def test_low_fit(self):
        self.assertTrue(self.decide(row(), "a bakery chain")[4].startswith("low fit"))


class Bridge(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        src = sqlite3.connect(self.tmp / "s.db")
        src.execute("create table co(id integer primary key, name text, website text, domain text, location text, "
                    "description text, one_liner text, tags text, team_size int, email text, email_source text, "
                    "tier text, status text)")
        src.execute("insert into co values (1,'Voltlet','https://voltlet.example','voltlet.example','Paris','',"
                    "'battery firmware','',6,'hello@voltlet.example','https://voltlet.example/contact','hardware',"
                    "'drafted')")
        src.execute("insert into co values (2,'Quiet','https://quiet.example','quiet.example','Paris','','x','',3,"
                    "null,null,'general','no_email')")
        src.commit()
        src.close()
        self.con = jobsdb.connect(self.tmp / "j.db")
        self.addCleanup(self.con.close)

    def test_only_drafted_with_address_and_idempotent(self):
        with redirect_stdout(io.StringIO()):
            self.assertEqual(startups.find(self.con, self.tmp / "s.db"), (1, 1))
            self.assertEqual(startups.find(self.con, self.tmp / "s.db"), (1, 0))
        r = self.con.execute("SELECT track, contact_email, contact_source, title FROM postings").fetchone()
        self.assertEqual(tuple(r), ("startups", "hello@voltlet.example", "https://voltlet.example/contact",
                                    "Voltlet (company)"))


class PermitGate(unittest.TestCase):
    def offer(self, **flags):
        return mock.patch.object(startup_outreach, "offer", lambda: {**CFG["offer"], **flags})

    def test_no_invoicing_or_commission_while_flags_are_off(self):
        with self.offer():
            text = startup_outreach.offer_line() + startup_outreach.trial_line()
        for word in ("commission", "per task", "paid trial"):
            self.assertNotIn(word, text)
        self.assertIn("internship agreement", text)

    def test_flags_on_allow_them(self):
        with self.offer(freelance_invoicing=True, commission=True):
            self.assertIn("commission", startup_outreach.offer_line())

    def test_registered_as_a_prospects_track(self):
        self.assertEqual(tracks.meta("startups")["kind"], "prospects")
        self.assertTrue(hasattr(tracks.get("startups"), "find"))


if __name__ == "__main__":
    unittest.main()

"""tools/tracks/rules.py: a JSON-only track judges postings like a hand-written module."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import tracks  # noqa: E402
from tracks import common, internship, rules  # noqa: E402


class NoHistory:
    def find(self, *a):
        return None


def internship_as_rules() -> dict:
    """The internship module's lists, written as a "decide" block."""
    deal = ["alternance", "permanent_contract", "clearance", "fluent_french",
            {"rx": internship.DEAL[4][0], "why": internship.DEAL[4][1]}, "defence"]
    return {"min_score": internship.DEFAULT_MIN, "title_only_slack": internship.TITLE_ONLY_SLACK,
            "title_ok": internship.TITLE_OK.pattern, "title_kill": internship.TITLE_KILL.pattern,
            "deal": deal, "pos": [list(p) for p in internship.POS], "pen": [list(p) for p in internship.PEN]}


ROWS = [  # (title, description)
    ("Stage systèmes embarqués STM32 H/F", "Firmware en C sur STM32, bus CAN, banc de test, Python. Durée 6 mois."),
    ("Stage firmware - défense", "Systèmes pour la défense nationale."),
    ("Internship embedded software", "Habilitation secret défense requise."),
    ("Stage électronique de puissance", "Français courant exigé. Convertisseur DC-DC, onduleur."),
    ("Alternance ingénieur embarqué", "Contrat d'apprentissage de 3 ans."),
    ("Stage marketing digital", "Réseaux sociaux."),
    ("Ingénieur logiciel embarqué", "CDI."),
    ("Stage validation logiciel", "Tests sur FPGA en VHDL, LabVIEW, HIL. Un peu de Python."),
    ("Stage robotique ROS2", ""),
]


class RulesTrack(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        cfg = {"track": {"name": "eng", "kind": "postings", "module": "rules", "role_type": "internship"},
               "decide": internship_as_rules()}
        (self.tmp / "eng.json").write_text(json.dumps(cfg), encoding="utf-8")
        shutil.copy(tracks.CONFIG_DIR / "internship.json", self.tmp / "internship.json")
        self.p = mock.patch.object(tracks, "CONFIG_DIR", self.tmp)
        self.p.start()
        common._LIMITS.clear()
        self.addCleanup(self.p.stop)
        self.addCleanup(common._LIMITS.clear)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_same_verdicts_as_internship_module(self):
        bound = rules.bind("eng")
        self.assertEqual(bound.DEFAULT_MIN, internship.DEFAULT_MIN)
        with mock.patch.object(internship, "SIGNALS", {}):
            for title, desc in ROWS:
                row = {"title": title, "company": "Acme", "url": "", "portal": "x"}
                a = internship.decide(row, desc, NoHistory(), internship.DEFAULT_MIN)
                b = bound.decide(row, desc, NoHistory(), bound.DEFAULT_MIN)
                self.assertEqual(a[0], b[0], title)
                self.assertEqual(a[1], b[1], title)

    def test_named_gate_and_unknown_gate(self):
        spec = {"deal": ["fluent_french"]}
        self.assertEqual(rules.deal_breaker(spec, "stage", "francais courant exige"), "fluent French required")
        with self.assertRaises(SystemExit):
            rules.gates({"deal": ["no_such_gate"]})

    def test_min_body_and_title_only_when(self):
        spec = {"deal": ["defence", "alternance"]}
        self.assertEqual(rules.deal_breaker(spec, "stage", "secteur defense"), "")  # one side remark
        self.assertEqual(rules.deal_breaker(spec, "stage", "defense et defense"), "defence/nuclear")
        self.assertEqual(rules.deal_breaker(spec, "stage firmware", "offres en alternance"), "")  # body menu
        self.assertEqual(rules.deal_breaker(spec, "ingenieur", "offres en alternance"), "alternance")


class MarketPackGates(unittest.TestCase):
    def test_fluent_local_comes_from_the_market(self):
        spec = {"deal": ["fluent_local"], "market": "fr"}
        self.assertEqual(rules.deal_breaker(spec, "stage", "francais courant exige"), "fluent local language required")
        self.assertEqual(rules.deal_breaker(spec, "intern", "english team"), "")
        with self.assertRaises(SystemExit):
            rules.gates({"deal": ["fluent_local"]})  # no market: nothing to mean

    def test_market_words_widen_a_named_gate(self):
        import market
        with mock.patch.object(market, "gate_words", lambda cc, g: "festanstellung" if cc == "de" else ""):
            self.assertEqual(rules.deal_breaker({"deal": ["permanent_contract"], "market": "de"}, "x", "festanstellung"),
                             "not an internship contract")
            self.assertEqual(rules.deal_breaker({"deal": ["permanent_contract"]}, "x", "festanstellung"), "")

    def test_shipped_packs_are_valid(self):
        import market
        for cc in market.available():
            with self.subTest(market=cc):
                m = market.load(cc)
                rules.gates({"deal": m.get("deal", []), "market": cc})  # every listed gate resolves
                for rx in m.get("gate_words", {}).values():
                    rules._rx(rx)


if __name__ == "__main__":
    unittest.main()

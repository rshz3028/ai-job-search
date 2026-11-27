"""Interview-signal bonus in the internship ranker (config/interview_signals.json)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from tracks import internship  # noqa: E402

SIG = {
    "max_bonus": 30,
    "hooks": [{"label": "CAN-analysis", "bonus": 10, "rx": "can ?fd|bus can"},
              {"label": "sensor-fusion", "bonus": 10, "rx": "kalman"}],
    "companies": {"bonus": 8, "label": "auto", "rx": "renault|valeo"},
    "portals": {"linkedin": 5, "hellowork": -5},
}


def test_hooks_company_and_portal_add_up():
    sig = dict(SIG, max_bonus=50)
    b, labs = internship.signal_bonus("Stage essais CAN FD", "filtre de Kalman", "Renault Group", "linkedin", sig)
    assert b == 10 + 10 + 8 + 5
    assert labs == ["*CAN-analysis", "*sensor-fusion", "*auto"]


def test_bonus_is_capped():
    sig = dict(SIG, max_bonus=12)
    assert internship.signal_bonus("can fd", "kalman", "valeo", "linkedin", sig)[0] == 12


def test_no_match_and_hellowork_penalty():
    assert internship.signal_bonus("Stage web", "react", "Acme", "hellowork", SIG) == (-5, [])


def test_missing_config_means_no_bonus():
    assert internship.signal_bonus("can fd", "kalman", "renault", "linkedin", {}) == (0, [])


def test_shipped_config_loads_and_regexes_compile():
    import re
    import pytest
    if not internship.SIGNALS_FILE.exists():
        pytest.skip("config/interview_signals.json is personal (gitignored); absent in a public clone")
    sig = internship.load_signals()
    assert sig["hooks"]
    for h in sig["hooks"]:
        re.compile(h["rx"])
    re.compile(sig["companies"]["rx"])

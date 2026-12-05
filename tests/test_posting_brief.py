import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import posting_brief as pb  # noqa: E402

POSTING = """Embedded Software Intern
ACME Robotics · Paris, France
Seniority: Internship
About us
ACME is a world leader in robots founded in 1950 with 20,000 employees in 40 countries.
We value curiosity and teamwork.
Applicants must hold EU nationality for this role.
Your missions
Develop STM32 firmware in C for motor control.
Integrate CAN bus diagnostics.
Profile
MSc in embedded systems. Python and Git.
Fluent French required.
What we offer
Free lunch, gym, ticket restaurant and a great team spirit.
Duration: 6 months, start ASAP. Gratification 1 200 EUR/month.
Diversity
We are an equal opportunity employer.
"""


def test_drops_boilerplate_keeps_core():
    b = pb.brief(POSTING)
    assert "world leader" not in b and "gym" not in b and "equal opportunity" not in b
    assert "Seniority" not in b
    for s in ("STM32 firmware", "CAN bus", "MSc in embedded", "Fluent French required"):
        assert s in b


def test_gate_lines_from_dropped_sections_are_kept():
    b = pb.brief(POSTING)
    assert "EU nationality" in b
    assert "6 months" in b and "1 200 EUR" in b


def test_cap_keeps_requirements_and_gates():
    filler = "\n".join(f"Intro sentence number {i} about the team and products." for i in range(200))
    text = f"Title\n{filler}\nProfile\nC and RTOS experience.\nNationality: EU citizens only.\n"
    b = pb.brief(text, 800)
    assert "C and RTOS experience." in b and "EU citizens only" in b
    assert len(b) < 1500


def test_gate_regex_word_boundaries():
    assert not pb.GATE.search(pb.fold("ingenieur logiciel"))
    assert pb.GATE.search(pb.fold("1200 EUR par mois"))
    assert not pb.GATE.search(pb.fold("cdiscount partner"))


def test_llm_brief_off_returns_none(monkeypatch):
    import local_llm
    monkeypatch.setattr(local_llm, "available", lambda: False)
    assert pb.llm_brief(POSTING) is None


def test_llm_brief_drops_invented_keywords(monkeypatch):
    import local_llm
    monkeypatch.setattr(local_llm, "ask_json", lambda prompt, timeout=120: {
        "role": "Embedded Software Intern", "keywords": ["STM32", "CAN", "Kubernetes"], "missions": ["firmware"]})
    out = pb.llm_brief(POSTING)
    assert "STM32" in out and "Kubernetes" not in out
    assert "EU nationality" in out  # gate lines printed verbatim from the text

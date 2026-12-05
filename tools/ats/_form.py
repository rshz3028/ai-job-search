"""Shared helpers for scripted submitters (tools/ats/<name>/apply.py): answers from the profile, label matching,
filling, and the required-field scan. Everything a form asks is answered from the user's single profile only;
an unmatched required question is reported, never guessed."""
from __future__ import annotations

import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

CONFIRM_RX = re.compile(r"thank you for (applying|your application)|application (has been |was )?(received|submitted)|"
                        r"merci pour votre candidature|candidature (a bien ete |a ete )?(envoyee|recue|transmise)", re.I)


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def parse_answers(lines: list[str]) -> dict[str, str]:
    """Screening tables ('| Field / Champ | Answer |') -> {folded label: answer}. Each ' / '-separated label is a key."""
    out: dict[str, str] = {}
    for ln in lines:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < 2 or not cells[0] or set(cells[0]) <= set("-: ") or cells[0].lower() in ("field", "question"):
            continue
        answer = cells[1]
        for label in re.split(r"\s+/\s+", cells[0]):
            key = fold(label)
            if key and key not in out:
                out[key] = answer
    return out


def match(label: str, answers: dict[str, str]) -> str | None:
    """Best answer for a form label: exact folded label, else the longest known label the form label contains
    (at least two words, or one word of 5+ letters, so 'name' alone never answers 'company name')."""
    f = fold(label).replace(" required", "").strip()
    if not f:
        return None
    if f in answers:
        return answers[f]
    best = None
    for k in answers:
        if (len(k.split()) >= 2 or len(k) >= 5) and re.search(rf"\b{re.escape(k)}\b", f):
            if best is None or len(k) > len(best):
                best = k
    return answers[best] if best else None


@dataclass
class Job:
    url: str
    cv: str
    letter: str = ""
    first: str = ""
    last: str = ""
    email: str = ""
    phone: str = ""
    city: str = ""
    linkedin: str = ""
    answers: dict = field(default_factory=dict)

    @classmethod
    def from_profile(cls, url: str, cv: str, letter: str = "") -> "Job":
        import user_profile as up
        first, last = up.names()
        loc = up.contact("location")
        return cls(url=url, cv=cv, letter=letter, first=first, last=last, email=up.contact("email"),
                   phone=up.contact("phone"), city=loc.split(",")[0].strip(), linkedin=up.contact("linkedin"),
                   answers=parse_answers(up.load().get("screening", [])))


# ---------------------------------------------------------------- page helpers (Playwright, sync)
def fill_first(page, selectors: list[str], value: str) -> bool:
    """Type value into the first visible, empty-or-different field matching any selector (any frame)."""
    if not value:
        return False
    from portal_login import visible
    for sel in selectors:
        el = visible(page, sel)
        if el is not None:
            el.fill(value)
            return True
    return False


def upload(page, selectors: list[str], path: str) -> bool:
    if not path:
        return False
    from portal_login import frames
    for sel in selectors:
        for fr in frames(page):
            loc = fr.locator(sel)
            if loc.count():
                loc.first.set_input_files(path)
                return True
    return False


SCAN_JS = r"""() => {
  const out = [];
  const lab = el => {
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l) return l.innerText; }
    const w = el.closest('label, fieldset, [class*=field], [class*=question]');
    return (el.getAttribute('aria-label') || (w ? w.innerText : '') || el.name || '').split('\n')[0];
  };
  for (const el of document.querySelectorAll('input, textarea, select')) {
    const t = (el.type || '').toLowerCase();
    if (['hidden', 'submit', 'button', 'file', 'search'].includes(t)) continue;
    const req = el.required || el.getAttribute('aria-required') === 'true';
    if (!req || el.disabled || !(el.offsetWidth || el.offsetHeight)) continue;
    let empty;
    if (t === 'checkbox' || t === 'radio') {
      empty = el.name ? !document.querySelector(`input[name="${CSS.escape(el.name)}"]:checked`) : !el.checked;
    } else empty = !String(el.value || '').trim();
    if (empty) out.push({id: el.id, name: el.name, tag: el.tagName.toLowerCase(), type: t, label: lab(el).trim()});
  }
  return out;
}"""


def unfilled_required(page) -> list[dict]:
    """Required, visible, still-empty fields in every frame: [{id, name, tag, type, label}]."""
    from portal_login import frames
    out = []
    for fr in frames(page):
        try:
            out += fr.evaluate(SCAN_JS)
        except Exception:
            continue
    seen, uniq = set(), []
    for f in out:
        k = f["name"] or f["id"] or f["label"]
        if k not in seen:
            seen.add(k)
            uniq.append(f)
    return uniq


def answer_required(page, job: Job) -> str:
    """Fill each required empty text field from the profile answers; return the first label no answer covers
    ('' when all are covered). Selects, checkboxes and radios are only reported: a submitter handles its own widgets."""
    from portal_login import frames
    for f in unfilled_required(page):
        ans = match(f["label"], job.answers)
        if ans is None or f["tag"] == "select" or f["type"] in ("checkbox", "radio"):
            return f["label"] or f["name"] or f["id"] or "?"
        sel = f"#{f['id']}" if f["id"] else f"[name=\"{f['name']}\"]"
        for fr in frames(page):
            loc = fr.locator(sel)
            if loc.count():
                loc.first.fill(ans)
                break
    return ""

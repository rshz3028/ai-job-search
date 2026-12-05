"""Generic track: decide() compiled from the track config's "decide" block, so a new postings track is JSON only.

A track whose header says "module": "rules" is judged here. Its config carries:

  "decide": {
    "min_score": 50,                 # fit threshold (DEFAULT_MIN); title-only rows pass at min - title_only_slack
    "title_only_slack": 15,
    "base": 20,                      # starting score
    "title_ok":   "<rx>",            # the title must match (e.g. internship words); optional
    "title_kill": "<rx>",            # a title match discards (wrong field); optional
    "deal": ["clearance", "fluent_french", "defence",          # named gates (NAMED below) ...
             {"rx": "<rx>", "why": "<reason>", "where": "title|any",   # ... or inline ones
              "title_only_when": "<rx>",   # when the title matches this, look at the title only (menus in bodies)
              "min_body": 2}],             # body-only hits needed (side remarks: 'defense' once is not enough)
    "pos": [["<rx>", 8, "label"], ...],   # skills: + weight in the body, x3 in the title
    "pen": [["<rx>", 10, "label"], ...],  # never-claim stacks: - weight (x1.5 when frequent), flagged
    "signals": true                       # add the interview-signal bonus (config/interview_signals.json)
  }
  "market": "fr"                     # optional market pack (config/markets/fr.json): its gate_words are OR-ed onto
                                     # the named gates, and "fluent_local" means that market's language gate

Every regex runs on folded text (lowercase, no accents). The shared hard gates (clearance, fluent French,
defence) are named here once; a track lists them, it never re-types a weaker copy. User excludes and learned
rules ("limits.exclude", "learned") still apply first through common.config_gate().
"""
from __future__ import annotations

import re
from functools import lru_cache
from types import SimpleNamespace

from .common import CLEARANCE, DEFENCE, FLUENT_FR, config_gate, fold, handled, track_config

DEFAULT_MIN = 50
TITLE_ONLY_SLACK = 15

NAMED = {  # name -> (rx, why); the library of gates any track may list
    "clearance": CLEARANCE,
    "fluent_french": FLUENT_FR,
    "defence": DEFENCE,
    "alternance": (r"alternance|apprentissage|apprenti\b|work[- ]study", "alternance"),
    "permanent_contract": (r"\bcdi\b|\bcdd\b|\bvie\b|v\.i\.e|interim", "not an internship contract"),
    "full_time": (r"full[- ]time|temps plein|\b35 ?h\b", "full-time"),
    "driving_licence": (r"permis (b )?(obligatoire|exige|indispensable|requis)|driving licen[cs]e (is )?(required|mandatory)",
                        "driving licence required"),
    "senior": (r"\bsenior\b|\bconfirme\b|\b([5-9]|1\d)\+? ?(ans|years)", "senior level"),
    "management": (r"\bmanager\b|team lead|chef d.?equipe|responsable d.?equipe", "management role"),
    "short_internship": (r"stage de [123] mois|duree ?: ?[123] mois|\b[23] months\b", "duration"),
}
DEFAULT_GATE_OPTS = {  # behaviour the hand-written internship track had, kept for the same named gates
    "alternance": {"title_only_when": r"\bstage\b|stagiaire|intern\b|internship|\bpfe\b|\btfe\b"},
    "permanent_contract": {"title_only_when": r"\bstage\b|stagiaire|intern\b|internship|\bpfe\b|\btfe\b"},
    "defence": {"min_body": 2},
}


@lru_cache(maxsize=512)
def _rx(pattern: str) -> re.Pattern:
    return re.compile(pattern)


def gates(spec: dict) -> list[dict]:
    """The "deal" list as {rx, why, where, title_only_when, min_body} dicts (names resolved from NAMED, widened by
    the market pack named in spec["market"])."""
    import market
    cc = spec.get("market", "")
    out = []
    for g in spec.get("deal", []):
        if isinstance(g, str):
            local = market.gate_words(cc, g)
            if g == "fluent_local":
                if not local:
                    raise SystemExit(f"gate 'fluent_local' needs a market pack with gate_words.fluent_local (market {cc!r})")
                rx, why = local, "fluent local language required"
            elif g not in NAMED:
                raise SystemExit(f"unknown gate {g!r}; named gates: {', '.join(NAMED)}, fluent_local")
            else:
                rx, why = NAMED[g]
                rx = f"{rx}|{local}" if local else rx
            out.append({"rx": rx, "why": why, **DEFAULT_GATE_OPTS.get(g, {})})
        else:
            out.append(dict(g))
    return out


def deal_breaker(spec: dict, ft: str, fb: str) -> str:
    """First gate that fires on folded title ft / body fb -> its reason, else ""."""
    for g in gates(spec):
        rx = _rx(g["rx"])
        if rx.search(ft):
            return g["why"]
        if g.get("where", "any") == "title":
            continue
        if g.get("title_only_when") and _rx(g["title_only_when"]).search(ft):
            continue
        if len(rx.findall(fb)) >= int(g.get("min_body", 1)):
            return g["why"]
    return ""


def score(spec: dict, title: str, body: str):
    """(score 0-100, hits, flags, dead). dead = a deal-breaker fired (its reason is flags[0])."""
    ft, fb = fold(title), fold(body)
    if re.search(r"status: (closed|expired)", fb):
        return 0, [], ["expired"], True
    why = deal_breaker(spec, ft, fb)
    if why:
        return 0, [], [why], True
    s, hits = int(spec.get("base", 20)), []
    for rx, w, lab in spec.get("pos", []):
        if _rx(rx).search(ft):
            s += 3 * w
            hits.append(lab.upper())
        elif _rx(rx).search(fb):
            s += w
            hits.append(lab)
    flags = []
    for rx, w, lab in spec.get("pen", []):
        n = len(_rx(rx).findall(fb)) + 2 * len(_rx(rx).findall(ft))
        if n:
            s -= w if n < 3 else int(w * 1.5)
            flags.append(lab)
    return max(0, min(100, s)), hits, flags, False


def decide_for(track: str, row, desc: str, lk, min_score: int):
    """Return (stage, score, hits, flags, reason) for one posting of a "rules" track."""
    v = handled(row, lk)
    if v:
        return v
    cfg = track_config(track)
    spec = {**(cfg.get("decide") or {}), "market": cfg.get("market", "")}
    t = row["title"] or ""
    why = config_gate(track, t, desc)
    if why:
        return "discarded", 0, "", "", "deal-breaker: " + why
    ft = fold(t)
    if spec.get("title_ok") and not _rx(spec["title_ok"]).search(ft):
        return "discarded", None, "", "", "title not in scope"
    if spec.get("title_kill") and _rx(spec["title_kill"]).search(ft):
        return "discarded", None, "", "", "off-field title"
    s, hits, flags, dead = score(spec, t, desc or t)
    if dead:
        return "discarded", 0, "", ",".join(flags), "deal-breaker: " + (flags[0] if flags else "?")
    if desc and spec.get("signals"):
        from .internship import signal_bonus  # the interview-signal bonus is shared, not per track
        keys = row.keys() if hasattr(row, "keys") else []
        bonus, labs = signal_bonus(t, desc, row["company"] if "company" in keys else "",
                                   row["portal"] if "portal" in keys else "")
        s, hits = max(0, min(100, s + bonus)), labs + hits
    slack = int(spec.get("title_only_slack", TITLE_ONLY_SLACK))
    flag_txt = ",".join(flags + ([] if desc else ["title-only"]))
    if min_score >= 0 and s < (min_score if desc else min_score - slack):
        return "discarded", s, ",".join(hits), flag_txt, f"low fit {s}"
    return "fit", s, ",".join(hits), flag_txt, ""


def bind(track: str) -> SimpleNamespace:
    """The module interface (DEFAULT_MIN, TITLE_ONLY_SLACK, decide) for one track, so many tracks share this file."""
    spec = track_config(track).get("decide") or {}
    return SimpleNamespace(
        __name__=f"{__name__}[{track}]",
        DEFAULT_MIN=int(spec.get("min_score", DEFAULT_MIN)),
        TITLE_ONLY_SLACK=int(spec.get("title_only_slack", TITLE_ONLY_SLACK)),
        decide=lambda row, desc, lk, min_score: decide_for(track, row, desc, lk, min_score),
    )

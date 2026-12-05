#!/usr/bin/env python3
"""The user's hard document rules (user/rules.json), checked on every CV and letter by tools/build_verify.py.

  python tools/doc_rules.py check <file.json|text>   # FAIL lines for a document JSON or a text, exit 1 on a hit
  python tools/doc_rules.py show                     # the rules in one line each

rules.json:
  forbidden  [{rx, why}]   case-insensitive regex that must not occur (bilingual, C1, end dates, hedges, ...)
  unclaimed  [rx]          never-claim skills (accents folded); built from the profile's never_claim list
  required   [{rx, why}]   regex that must occur (e.g. 'available immediately')
  letter     {closing: {en, fr}, no_long_dashes: bool}
The engine ships no personal rule: a fresh user starts from user.example/rules.json and adds rules as they are
stated ("never write X" -> a forbidden entry, at once).
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

_CACHE: dict = {}


def load() -> dict:
    p = paths.user_file("rules.json")
    try:
        mt = p.stat().st_mtime
    except OSError:
        return {}
    if _CACHE.get("key") != (p, mt):
        _CACHE["key"], _CACHE["data"] = (p, mt), json.loads(p.read_text(encoding="utf-8"))
    return _CACHE["data"]


def fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def unclaimed() -> list[str]:
    return list(load().get("unclaimed", []))


def closing(lang: str) -> str:
    return (load().get("letter", {}).get("closing", {}) or {}).get(lang, "")


def checks(text: str, kind: str = "document") -> list[tuple[bool, str, str]]:
    """(passed, check name, detail) per rule, for a document's JSON text (or any text)."""
    r = load()
    out = []
    for rule in r.get("forbidden", []):
        m = re.search(r".{0,30}(" + rule["rx"] + r").{0,30}", text, re.I)
        out.append((not m, f"{kind}: {rule['why']}", m.group(0) if m else ""))
    folded = fold(text)
    hits = [rx for rx in r.get("unclaimed", []) if re.search(fold(rx), folded)]
    out.append((not hits, f"{kind} no never-claim terms", ", ".join(hits)))
    for rule in r.get("required", []):
        out.append((bool(re.search(rule["rx"], text, re.I)), f"{kind}: {rule['why']}", "missing"))
    return out


def problems(text: str, lang: str = "") -> list[str]:
    """Failed forbidden / never-claim rules only (no 'required': for fragments such as profile strings)."""
    return [f"{name}: {det}" for ok, name, det in checks(text) if not ok and det != "missing"]


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "show":
        r = load()
        for rule in r.get("forbidden", []):
            print(f"forbidden {rule['rx']}  ({rule['why']})")
        print("unclaimed " + ", ".join(r.get("unclaimed", [])))
        for rule in r.get("required", []):
            print(f"required {rule['rx']}  ({rule['why']})")
        print("letter " + json.dumps(r.get("letter", {}), ensure_ascii=False))
        return 0
    if argv[0] == "check" and len(argv) > 1:
        p = Path(argv[1])
        text = p.read_text(encoding="utf-8") if p.exists() else " ".join(argv[1:])
        res = checks(text)
        for ok, name, det in res:
            if not ok:
                print(f"FAIL {name}: {det}")
        return 1 if any(not ok for ok, _, _ in res) else 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

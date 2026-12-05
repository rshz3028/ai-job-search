#!/usr/bin/env python3
"""Market packs: what a track in one country starts from (config/markets/<cc>.json; user/markets/<cc>.json wins).

  python tools/market.py list            # available markets
  python tools/market.py show fr         # portals, browser boards, gates, notes (what /new-track copies)

A pack holds engine data only: default portals, browser-only boards, the deal-breaker gates a track should list,
local words OR-ed onto the named gates of tools/tracks/rules.py ("gate_words"), and the market's
"fluent local language required" gate (fluent_local). Personal choices stay in the track and the profile.
"""
from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

DIRS = (paths.USER / "markets", paths.ROOT / "config" / "markets")


def available() -> list[str]:
    return sorted({f.stem for d in DIRS if d.is_dir() for f in d.glob("[a-z]*.json")})


@lru_cache(maxsize=16)
def load(cc: str) -> dict:
    """The pack for country code cc ({} for "" or an unknown code)."""
    for d in DIRS:
        f = d / f"{(cc or '').lower()}.json"
        if cc and f.is_file():
            return json.loads(f.read_text(encoding="utf-8"))
    return {}


def gate_words(cc: str, gate: str) -> str:
    return load(cc).get("gate_words", {}).get(gate, "")


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "list":
        for cc in available():
            print(f"{cc}  {load(cc).get('country', '')}")
        return 0
    if argv[0] == "show" and len(argv) > 1:
        m = load(argv[1])
        if not m:
            print(f"no market pack '{argv[1]}'; available: {', '.join(available()) or 'none'}")
            return 1
        print(f"{m.get('country', argv[1])}: query languages {', '.join(m.get('query_langs', []))}")
        print("portals: " + ", ".join(m.get("portals", [])))
        print("browser boards: " + ", ".join(m.get("browser_boards", {})))
        print("deal gates: " + ", ".join(m.get("deal", [])) + "  (local words for: "
              + ", ".join(m.get("gate_words", {})) + ")")
        if m.get("notes"):
            print("notes: " + m["notes"])
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

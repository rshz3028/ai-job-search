"""Pipeline tracks: one per job situation, discovered from user/tracks/*.json (paths.tracks_dir()). Tracks run
side by side.

A track is two files:
  user/tracks/<name>.json     a "track" header (name, kind, module, status, role_type, label, daily_cap, documents,
                              rules) + what to search for and where: location, jobage_days, portals, keyword families
  tools/tracks/<module>.py    how to judge a target: DEFAULT_MIN, TITLE_ONLY_SLACK and
                              decide(row, desc, lk, min_score) -> (stage, score, hits, flags, reason)
A postings track can skip the Python file: "module": "rules" plus a "decide" block in its config (named gates,
skill and penalty regexes, title filters; tools/tracks/rules.py). Then a track is one JSON file.

kind: "postings" (find postings -> rank -> tailored documents -> submit) or "prospects" (find companies -> rank ->
published contact -> one email). status: "active" or "paused"; paused tracks keep their data but are left out of
start.py, autopilot and `names(active_only=True)`.

Every pipeline command takes --track <name> (default: internship). To add a situation, run /new-track (or copy the
closest track's two files and change them). A config file is all the registration there is.
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # tools/
import paths  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = paths.tracks_dir()
DEFAULT = "internship"
KINDS = ("postings", "prospects")
STATUSES = ("active", "paused")
HEADER_KEYS = ("name", "kind", "module", "status", "role_type", "label", "daily_cap", "documents", "rules")


def _load_configs(config_dir: Path = CONFIG_DIR) -> dict[str, dict]:
    out = {}
    for f in sorted(config_dir.glob("*.json")):
        try:
            out[f.stem] = json.loads(f.read_text(encoding="utf-8"))
        except ValueError as e:
            raise SystemExit(f"bad track config {f}: {e}") from e
    return out


def header(cfg: dict, name: str) -> dict:
    """The config's "track" block with defaults filled in (an old config without one is a postings track)."""
    h = dict(cfg.get("track") or {})
    h.setdefault("name", name)
    h.setdefault("kind", "postings")
    h.setdefault("module", name)
    h.setdefault("status", "active")
    h.setdefault("role_type", name)
    h.setdefault("label", name)
    h.setdefault("daily_cap", None)
    h.setdefault("documents", "")
    h.setdefault("rules", [])
    if h["kind"] not in KINDS:
        raise SystemExit(f"track {name}: kind {h['kind']!r} not in {KINDS}")
    if h["status"] not in STATUSES:
        raise SystemExit(f"track {name}: status {h['status']!r} not in {STATUSES}")
    return h


_CONFIGS = _load_configs()
META = {n: header(c, n) for n, c in _CONFIGS.items()}
TRACKS: dict = {}
for _n, _h in META.items():
    _m = importlib.import_module(f"{__name__}.{_h['module']}")
    TRACKS[_n] = _m.bind(_n) if hasattr(_m, "bind") else _m  # "rules": one shared module, bound per track


def names(active_only: bool = False) -> list[str]:
    return [n for n in TRACKS if not active_only or META[n]["status"] == "active"]


def get(name: str):
    if name not in TRACKS:
        raise SystemExit(f"unknown track {name!r}; tracks: {', '.join(TRACKS)}")
    return TRACKS[name]


def meta(name: str) -> dict:
    get(name)
    return META[name]


def config(name: str) -> dict:
    get(name)
    return json.loads((CONFIG_DIR / f"{name}.json").read_text(encoding="utf-8"))


def role_types() -> list[str]:
    """Tracker role_type of every track (tracker.py / split_tracker.py accept these on top of the fixed ones)."""
    return sorted({h["role_type"] for h in META.values()})


def set_status(name: str, status: str) -> None:
    """Pause or resume a track: rewrites only the header's status in its config file."""
    if status not in STATUSES:
        raise SystemExit(f"status must be one of {STATUSES}")
    cfg = config(name)
    cfg.setdefault("track", {})["status"] = status
    (CONFIG_DIR / f"{name}.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    META[name]["status"] = status


def from_argv(argv: list[str]) -> str:
    """--track <name> from a command line (removed from argv in place); default internship."""
    if "--track" in argv:
        i = argv.index("--track")
        name = argv[i + 1]
        del argv[i:i + 2]
        get(name)
        return name
    return DEFAULT

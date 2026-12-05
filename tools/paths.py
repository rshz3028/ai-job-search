#!/usr/bin/env python3
"""Where the engine finds the user's files: the gitignored user layer, with the pre-split locations as fallback.

The repo is the engine (tools, tracks, templates, docs: tracked, generic). Everything about one person lives in
`user/` (gitignored; `user.example/` is the tracked skeleton that `tools/bootstrap.py init` copies):

  user/profile.json          the single profile: facts, contact, mail, settings, projects, screening answers
  user/rules.json            hard document rules (forbidden / required phrases per language)
  user/CLAUDE.md             the user's own standing instructions (imported by the root CLAUDE.md)
  user/tracks/<name>.json    the user's pipeline tracks (search families, portals, limits); decide() code stays
                             in tools/tracks/

Set AIJOB_USER_DIR to keep the user layer elsewhere (a private repo, a synced folder).
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER = Path(os.environ.get("AIJOB_USER_DIR") or ROOT / "user")
EXAMPLE = ROOT / "user.example"
SKILL = ROOT / ".claude" / "skills" / "job-application-assistant"

PROFILE = USER / "profile.json"
RULES = USER / "rules.json"
USER_CLAUDE = USER / "CLAUDE.md"

# pre-split locations, read only by `user_profile.py migrate` and as a fallback while a workspace migrates
def _legacy(name: str) -> Path:
    """user/legacy/<name> (personal copy kept when the skill file became a pointer), else the skill folder."""
    kept = USER / "legacy" / name
    return kept if kept.exists() else SKILL / name


LEGACY = {
    "contact": ROOT / "profile.local.json",
    "profile_md": _legacy("01-candidate-profile.md"),
    "modules": _legacy("project_modules.json"),
    "screening": _legacy("10-screening-answers.md"),
}


def user_file(name: str) -> Path:
    """user/<name>, else user.example/<name> (a fresh clone runs on the example until init)."""
    p = USER / name
    return p if p.exists() else EXAMPLE / name


def tracks_dir() -> Path:
    """Where the track configs live: user/tracks, else the pre-split config/tracks, else user.example/tracks."""
    for d in (USER / "tracks", ROOT / "config" / "tracks", EXAMPLE / "tracks"):
        if d.is_dir() and any(d.glob("*.json")):
            return d
    return USER / "tracks"


def track_file(name: str) -> Path:
    return tracks_dir() / f"{name}.json"

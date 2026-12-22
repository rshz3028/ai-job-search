#!/usr/bin/env python3
"""Release guard: run before pushing this workspace to a public repository.

  python tools/release_check.py            # check every file git would publish (tracked + untracked, not ignored)
  python tools/release_check.py --all      # list every hit (default: first 3 per file, counts per kind)

The repo has two layers (docs/PIPELINE.md, "Engine and user layer"): the engine (tools, commands, templates, tests)
is meant to be public; the user layer (profile, tracker, track instances, documents, inbox state) is personal.
This check fails (exit 1) when a file that would be published
  - is a user-layer path (USER_LAYER below), or
  - contains a personal value from the profile (user/profile.json: name, contact, inboxes, and the profile's
    "private_terms": employers, school, project names the user never wants in the public engine), or
  - contains any other email address or phone number not on the allow list.
It prints file:line and the kind of hit, never the value itself. It changes nothing: untracking files
(`git rm --cached`) and removing them from history are the user's decisions.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER_LAYER = [  # glob-ish prefixes of personal files
    "user/", "CLAUDE.local.md", "profile.local.json", "job_search_tracker.csv", "data/", "documents/", "outreach/",
    "trackers/", "email_applications/", "job_scraper/skipped.tsv", "job_scraper/postings/",
    "config/tracks/", "config/interview_signals.json", "config/recipes/", "backups/",
]
KEEP = (".gitkeep", "README.md")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}", re.I)
PHONE = re.compile(r"(?<![\w.])\+\d{2}[\d .]{8,14}\d|(?<![\w.])0[67](?:[ .]?\d{2}){4}(?!\d)")
ALLOWED_EMAIL = re.compile(r"\.(test|invalid)$|@(evil\.io|acme\.\w+|[\w.-]*example[\w.-]*|otp\.workday\.com)$|"
                           r"^(prenom\.nom|tenant)@|@(example\.(com|org|net)|[\w-]+\.example|anthropic\.com|users\.noreply\.github\.com)$|"
                           r"^(noreply|no-reply|git|you|user|name|first\.last|jane|john)@|"
                           r"^[\w.+-]*(noreply|no-reply|donotreply|notifications)[\w.+-]*@", re.I)  # service senders


def _fake_phone(p: str) -> bool:
    """Placeholder / test numbers: all zeros after the prefix, or the 12345678 run."""
    d = re.sub(r"\D", "", p)
    return sum(c != "0" for c in d) <= 3 or d.endswith("12345678")


TEXT_EXT = {".md", ".py", ".json", ".txt", ".csv", ".tsv", ".js", ".ts", ".tex", ".yml", ".yaml", ".toml", ".sh",
            ".html", ".cfg", ".ini", ""}


def published_files() -> list[str]:
    out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                         capture_output=True, text=True, encoding="utf-8", check=True).stdout
    return [f for f in out.splitlines() if (ROOT / f).is_file()]


def personal_values() -> list[tuple[str, str]]:
    """(kind, value) pairs from the profile (contact, names, inboxes; the pre-split profile.local.json too)
    plus the name from a profile export's file name."""
    vals = []
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import user_profile
        prof = user_profile.load() if user_profile.paths.PROFILE.exists() else {}
    except Exception:
        prof = {}
    try:
        legacy = json.loads((ROOT / "profile.local.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        legacy = {}
    ident = prof.get("identity", {}) or {}
    sources = [legacy, prof.get("contact", {}) or {}, {"inbox": prof.get("mail", {}).get("inboxes", [])},
               {"name": [ident.get("name", ""), ident.get("last_name", "")]}]
    for d in sources:
        for k, v in d.items():
            if k.startswith("_"):
                continue
            for s in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else [v]):
                if isinstance(s, str) and len(s.strip()) >= 6 and s.strip().lower() not in ("none", "france"):
                    vals.append((k, s.strip()))
    for t in prof.get("private_terms", []) or []:  # employer, school, project names: any length >= 3
        if isinstance(t, str) and len(t.strip()) >= 3:
            vals.append(("term", t.strip()))
    for f in (ROOT / "documents").glob("*_PROFILE_EXPORT.md"):
        first = f.name.split("_")[0]
        if len(first) >= 4:
            vals.append(("name", first.title()))
    return vals


def in_user_layer(f: str) -> bool:
    return not f.endswith(KEEP) and any(f == p or f.startswith(p) for p in USER_LAYER)


def scan(files: list[str], values: list[tuple[str, str]]) -> dict[str, list[tuple[int, str]]]:
    pats = [(k, re.compile((r"\b" + re.escape(v) + r"\b") if k == "term" else re.escape(v), re.I)) for k, v in values]
    hits: dict[str, list[tuple[int, str]]] = {}
    for f in files:
        if Path(f).suffix.lower() not in TEXT_EXT:
            continue
        try:
            lines = (ROOT / f).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for i, line in enumerate(lines, 1):
            for k, rx in pats:
                if rx.search(line):
                    hits.setdefault(f, []).append((i, f"personal:{k}"))
            for m in EMAIL.finditer(line):
                if not ALLOWED_EMAIL.search(m.group(0)):
                    hits.setdefault(f, []).append((i, "email"))
            if any(not _fake_phone(m.group(0)) for m in PHONE.finditer(line)):
                hits.setdefault(f, []).append((i, "phone"))
    return hits


def main(argv: list[str]) -> int:
    show_all = "--all" in argv
    files = published_files()
    layer = [f for f in files if in_user_layer(f)]
    rest = [f for f in files if f not in layer and f != "tools/release_check.py"]
    hits = scan(rest, personal_values())
    print(f"release_check: {len(files)} files would be published")
    if layer:
        print(f"USER LAYER ({len(layer)} files; untrack with `git rm --cached <path>` and add to .gitignore):")
        for f in layer[: None if show_all else 15]:
            print(f"  {f}")
        if not show_all and len(layer) > 15:
            print(f"  ... {len(layer) - 15} more (--all)")
    if hits:
        kinds = Counter(k for v in hits.values() for _, k in v)
        print(f"PERSONAL DATA in {len(hits)} files ({', '.join(f'{k}={n}' for k, n in kinds.most_common())}):")
        for f, v in sorted(hits.items(), key=lambda kv: -len(kv[1])):
            shown = v if show_all else v[:3]
            print(f"  {f}: " + ", ".join(f"{i}:{k}" for i, k in shown) + ("" if len(shown) == len(v) else f" (+{len(v) - len(shown)})"))
    if not layer and not hits:
        print("OK: nothing personal would be published")
        return 0
    print("NOT READY: fix the files above (move personal text to the user layer), then run this again."
          " Note: files already pushed stay in git history until it is rewritten.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

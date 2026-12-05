"""Per-ATS knowledge: one folder per applicant-tracking system, so a new site is a folder, not code edits.

  tools/ats/<name>/login.json   {"label", "match": host regex, "presets": {<preset>: {selectors}}, "_notes"}
  tools/ats/<name>/quirks.md    what the ATS does (dated bullets); read before submitting there
  tools/ats/<name>/apply.py     optional scripted submitter (tools/submit.py): fill(page, job) -> result

portal_login.py takes its presets from here (a portal in config/portals.json names one with "preset").
Company career sites without a shared ATS keep their notes in docs/site_quirks.md.

CLI (python tools/ats <cmd>):
  list                       ATS folders: presets, submitter, quirk count
  which <url>                the ATS an apply URL belongs to
  quirks <url|name>          the ATS quirks plus the matching company-site notes (read this, not the whole file)
  add <name> "<finding>"     append a dated bullet to the ATS quirks (creates the folder for a new ATS)
"""
from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import re
import urllib.parse
from functools import lru_cache
from pathlib import Path

DIR = Path(__file__).resolve().parent
SITE_NOTES = DIR.parents[1] / "docs" / "site_quirks.md"


def names() -> list[str]:
    return sorted(d.name for d in DIR.iterdir()
                  if d.is_dir() and not d.name.startswith(("_", ".")) and ((d / "login.json").exists() or (d / "quirks.md").exists()))


@lru_cache(maxsize=None)
def info(name: str) -> dict:
    f = DIR / name / "login.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def presets() -> dict:
    """Every login preset any ATS folder defines: {preset name: selectors}."""
    out = {}
    for n in names():
        for k, v in info(n).get("presets", {}).items():
            out[k] = {a: b for a, b in v.items() if not a.startswith("_")}
    return out


def for_url(url: str) -> str | None:
    """The ATS whose host regex matches the URL (host + path), else None."""
    u = urllib.parse.urlsplit(url if "//" in url else "https://" + url)
    target = (u.netloc + u.path).lower()
    for n in names():
        rx = info(n).get("match")
        if rx and re.search(rx, target, re.I):
            return n
    return None


def _site_lines(url: str) -> list[str]:
    """Company-site notes whose text names this host (second-level label, e.g. 'stellantis' / 'groupe-psa')."""
    if not SITE_NOTES.exists():
        return []
    host = urllib.parse.urlsplit(url if "//" in url else "https://" + url).netloc.lower()
    parts = host.split(".")
    label = parts[-2] if len(parts) > 1 else host
    labels = {label, label.replace("-", " "), label.replace("-", "")}
    out, head = [], ""
    for ln in SITE_NOTES.read_text(encoding="utf-8").splitlines():
        if ln.startswith("## "):
            head = ln
        low = (head + " " + ln).lower()
        if ln.startswith(("- ", "  ")) and any(l in low for l in labels):
            out.append(ln)
    return out


def quirks(target: str) -> str:
    """ATS quirks for a name or URL, plus company-site lines for a URL."""
    is_url = "/" in target or "." in target
    name = for_url(target) if is_url else target
    parts = []
    if name and (DIR / name / "quirks.md").exists():
        parts.append((DIR / name / "quirks.md").read_text(encoding="utf-8").strip())
    if is_url:
        lines = _site_lines(target)
        if lines:
            parts.append("## Site notes (docs/site_quirks.md)\n" + "\n".join(lines))
    if not parts:
        return f"no notes for {target} (unknown ATS; record findings with: python tools/ats add <name> \"...\")"
    return "\n\n".join(parts)


def add(name: str, text: str) -> Path:
    d = DIR / name
    d.mkdir(exist_ok=True)
    f = d / "quirks.md"
    if not f.exists():
        f.write_text(f"# {name}: quirks\n\nRead before submitting on {name}. One bullet per finding, dated.\n\n", encoding="utf-8")
    body = f.read_text(encoding="utf-8").rstrip("\n")
    f.write_text(f"{body}\n- {text.strip()} ({_dt.date.today().isoformat()})\n", encoding="utf-8")
    return f


def submitter(name: str):
    """The ATS's scripted submitter module (tools/ats/<name>/apply.py) or None."""
    f = DIR / name / "apply.py"
    if not f.exists():
        return None
    spec = importlib.util.spec_from_file_location(f"ats_{name}_apply", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

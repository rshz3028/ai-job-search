#!/usr/bin/env python3
"""Set up a fresh clone and check that a workspace can run end to end.

  python tools/bootstrap.py init      # create user/ from user.example/ (or migrate the pre-split files), git hooks
  python tools/bootstrap.py doctor    # one line per check: ok | todo <fix> | info; exit 1 while anything is todo
  python tools/bootstrap.py reset     # /reset profile: copy user/ to backups/user-<time>/, then a fresh user/ from user.example/

A new user runs `init`, then `/setup` (profile interview), `/new-track` (one track per job situation), then the
`doctor` fixes it prints (IMAP app passwords, portal password, the job Chrome). tools/start.py prints one
`setup:` line while the essentials are missing (setup_line()).
Nothing here reads or prints a password: it only asks the keyring whether one is stored.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import paths  # noqa: E402

ROOT = paths.ROOT
COPY = ("profile.json", "rules.json", "CLAUDE.md")  # autodoc.json is optional (bulk composer): copied by hand


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def word_installed() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CLSID"))
        return True
    except OSError:
        return False


# ---------------------------------------------------------------- checks: (status, item, detail or fix)
def _own_profile() -> bool:
    return paths.PROFILE.exists()


def check_python():
    v = sys.version_info
    ok = v >= (3, 10)
    yield ("ok" if ok else "todo", "python", f"{v.major}.{v.minor}" if ok else "Python 3.10+ needed")
    for mod, why in (("keyring", "passwords (portals, IMAP)"), ("playwright", "portal logins")):
        found = importlib.util.find_spec(mod) is not None
        yield ("ok" if found else "todo", mod, why if found else f"pip install -r requirements.txt  ({why})")


def check_docs():
    node = shutil.which("node")
    docx = (ROOT / "templates" / "node_modules" / "docx").exists()
    yield ("ok" if node else "todo", "node", "CV/letter builder" if node else "install Node.js 18+ (templates/*/build.js)")
    yield ("ok" if docx else "todo", "templates/node_modules", "docx package" if docx else "cd templates && npm install")
    if word_installed():
        yield ("ok", "pdf converter", "Microsoft Word")
    elif shutil.which("soffice"):
        yield ("ok", "pdf converter", "LibreOffice (page breaks can differ from Word: check the PDF once)")
    else:
        yield ("todo", "pdf converter", "install Microsoft Word (Windows) or LibreOffice (soffice on PATH)")
    pop = [t for t in ("pdfinfo", "pdftotext") if not shutil.which(t)]
    yield ("todo" if pop else "ok", "poppler", f"install poppler ({', '.join(pop)} missing)" if pop else "pdfinfo, pdftotext")


def check_profile():
    import user_profile
    if not _own_profile():
        yield ("todo", "profile", "python tools/bootstrap.py init, then /setup (no user/profile.json yet)")
        return
    probs = user_profile.validate()
    yield ("todo" if probs else "ok", "profile", "; ".join(probs)[:160] + " -> /setup or python tools/user_profile.py set"
           if probs else (paths.PROFILE.relative_to(ROOT) if paths.PROFILE.is_relative_to(ROOT) else paths.PROFILE).as_posix())
    yield ("ok" if paths.RULES.exists() else "info", "rules",
           "user/rules.json" if paths.RULES.exists() else "using user.example/rules.json (add your own rules with /setup)")


def check_tracks():
    import tracks
    d = paths.tracks_dir()
    active = tracks.names(active_only=True)
    if d == paths.EXAMPLE / "tracks" or not active:
        yield ("todo", "tracks", "no active track of your own -> /new-track")
    else:
        yield ("ok", "tracks", f"{', '.join(active)} ({(d.relative_to(ROOT) if d.is_relative_to(ROOT) else d).as_posix()})")


def check_mail():
    import inbox
    import user_profile
    boxes = list(user_profile.get("mail.inboxes", []) or []) if _own_profile() else []
    if not boxes:
        yield ("todo", "mail", "python tools/user_profile.py set mail.inboxes '[\"you@example.com\"]'")
        return
    for a in boxes:
        has = bool(inbox.password(a))
        yield ("ok" if has else "todo", f"imap {a}",
               "app password stored" if has else f"! python tools/inbox.py set {a}   (Google account > App passwords)")


def check_portals():
    try:
        import keyring
        has = bool(keyring.get_password("ai-job-search", "_default"))
    except Exception:  # noqa: BLE001 - no keyring backend is reported, not raised
        has = False
    yield ("ok" if has else "todo", "portal password",
           "shared portal password stored" if has else "! python tools/portal_login.py set-default")
    s = socket.socket()
    s.settimeout(0.3)
    up = s.connect_ex(("127.0.0.1", 9222)) == 0
    s.close()
    yield ("info", "job chrome", "running on 9222" if up else "not running: python tools/portal_login.py chrome")


def check_repo():
    if not (ROOT / ".git").exists():
        yield ("info", "git", "not a git checkout")
        return
    hooks = _run(["git", "config", "core.hooksPath"])
    yield ("ok" if hooks == ".githooks" else "todo", "git hooks",
           ".githooks (graph rebuilt after each commit)" if hooks == ".githooks" else "git config core.hooksPath .githooks")
    yield ("ok" if shutil.which("graphify") else "info", "graphify",
           "code graph tool" if shutil.which("graphify") else "optional: pip install graphifyy (code questions)")


CHECKS = (check_python, check_docs, check_profile, check_tracks, check_mail, check_portals, check_repo)
ESSENTIAL = (check_profile, check_tracks, check_mail)


def results(checks=CHECKS) -> list[tuple[str, str, str]]:
    out = []
    for fn in checks:
        try:
            out += list(fn())
        except Exception as e:  # noqa: BLE001 - one broken check must not hide the others
            out.append(("todo", fn.__name__.replace("check_", ""), f"check failed: {type(e).__name__}: {e}"[:160]))
    return out


def doctor() -> int:
    rows = results()
    for st, item, det in rows:
        print(f"{st:4} {item:24} {det}")
    todo = sum(1 for st, _, _ in rows if st == "todo")
    print(f"{todo} to do" if todo else "ready")
    return 1 if todo else 0


def setup_line() -> str:
    """One line for tools/start.py while the essentials (profile, a track, inbox passwords) are missing, else ''."""
    todo = [f"{item}: {det}" for st, item, det in results(ESSENTIAL) if st == "todo"]
    if not todo:
        return ""
    return f"setup: {len(todo)} to do (python tools/bootstrap.py doctor) | " + " | ".join(todo[:2])[:160]


# ---------------------------------------------------------------- init
def sync_unclaimed() -> str:
    """user/rules.json "unclaimed" = the profile's never_claim list (regexes on folded text). The example rules file
    carries the example person's list; a real user must never inherit it. Returns the new list for printing."""
    import json
    import re

    import user_profile
    terms = [user_profile._fold(t) for t in user_profile.never_claim() if (t or "").strip()]
    rx = [r"\b" + re.escape(t) + r"\b" for t in terms]
    d = json.loads(paths.RULES.read_text(encoding="utf-8"))
    d["unclaimed"] = rx
    paths.RULES.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return ", ".join(terms) or "none"


def init() -> int:
    paths.USER.mkdir(parents=True, exist_ok=True)
    legacy = any(p.exists() for p in (paths.LEGACY["contact"], paths.LEGACY["modules"]))
    if not paths.PROFILE.exists() and legacy:
        import user_profile
        print("profile:", user_profile.migrate())
    own_profile = paths.PROFILE.exists()  # migrated just now or already there: its facts, not the example's
    for name in COPY:
        src, dst = paths.EXAMPLE / name, paths.USER / name
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
            print(f"created {dst.relative_to(ROOT) if dst.is_relative_to(ROOT) else dst} (from user.example)")
            if name == "rules.json" and own_profile:
                print(f"  never-claim rules taken from {paths.PROFILE.name}: {sync_unclaimed()}")
    if (ROOT / ".git").exists() and _run(["git", "config", "core.hooksPath"]) != ".githooks":
        _run(["git", "config", "core.hooksPath", ".githooks"])
        print("git hooks: core.hooksPath = .githooks")
    for d in ("data", "documents/applications", "trackers"):
        (ROOT / d).mkdir(parents=True, exist_ok=True)
    print("\nnext: /setup (fills user/profile.json from your CV), /new-track (what to search), then the fixes below\n")
    return doctor()


def reset() -> int:
    """Back up the whole user layer (backups/ is gitignored), then start it again from user.example (no migration)."""
    import time
    if paths.USER.exists() and any(paths.USER.iterdir()):
        dst = paths.USER.parent / "backups" / f"user-{time.strftime('%Y%m%d-%H%M%S')}"  # ROOT/backups by default
        shutil.copytree(paths.USER, dst)
        print(f"backup: {dst.as_posix()}")
        shutil.rmtree(paths.USER)
    paths.USER.mkdir(parents=True, exist_ok=True)
    for name in COPY:
        if (paths.EXAMPLE / name).exists():
            shutil.copy2(paths.EXAMPLE / name, paths.USER / name)
    print(f"user/ reset from user.example ({', '.join(COPY)}); no tracks of your own until /new-track")
    print("not touched: passwords in the keyring, documents/, the tracker, data/jobs.db")
    return 0


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    cmd = argv[0] if argv else "doctor"
    if cmd == "init":
        return init()
    if cmd == "doctor":
        return doctor()
    if cmd == "reset":
        return reset()
    print(__doc__)
    return 0 if cmd in ("-h", "--help") else 2


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    sys.exit(main(sys.argv[1:]))

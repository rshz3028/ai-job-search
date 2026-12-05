#!/usr/bin/env python3
"""Scripted submit: fill (and optionally send) one application in the job Chrome when its ATS has a submitter.

  python tools/submit.py <apply-url> --cv <cv.pdf> [--letter <letter.pdf>] [--dry-run]
  python tools/submit.py --which <apply-url>          # the ATS and whether a scripted submitter exists

Prints one result line:
  ready                          every field filled from the profile (--dry-run: nothing sent; the tab stays open)
  submitted                      sent and the confirmation was seen
  queued:<reason>                no submitter, CAPTCHA, missing upload, no confirmation ... (tab left open)
  unknown-question:<label>       a required question the profile does not answer (never guessed)

Submitters live in tools/ats/<name>/apply.py (fill(page, job, submit) -> result). Answers come only from the user's
single profile (user/profile.json: contact + screening). Without a submitter the agent uses playbook B (ff_inject).
Logins first: python tools/portal_login.py login <portal>. CAPTCHAs are never solved. Record with tools/app.py.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ats  # noqa: E402


def which(url: str) -> str:
    name = ats.for_url(url)
    if not name:
        return "unknown ATS: no scripted submitter (use playbook B)"
    return f"{name}: " + ("scripted submitter" if ats.submitter(name) else "no scripted submitter (use playbook B)")


def run(url: str, cv: str, letter: str = "", dry_run: bool = True) -> str:
    name = ats.for_url(url)
    mod = ats.submitter(name) if name else None
    if mod is None:
        return f"queued:no-submitter:{name or 'unknown'}"
    for f in (cv, letter):
        if f and not Path(f).is_file():
            return f"queued:missing-file:{f}"
    import portal_login
    from ats._form import Job
    job = Job.from_profile(url, str(Path(cv).resolve()), str(Path(letter).resolve()) if letter else "")
    if not (job.first and job.email):
        return "queued:profile-missing-name-or-email"
    br = portal_login.Browser(portal_login.load_cfg())
    try:
        page = br.ctx.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=45000)
        return mod.fill(page, job, submit=not dry_run)
    except Exception as e:  # noqa: BLE001 - report, leave the tab for the agent
        return f"queued:error:{type(e).__name__}:{str(e)[:100]}"
    finally:
        br.stop()  # disconnect only: the tab stays open for review or hand-off


def main(argv: list[str]) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    if argv[0] == "--which" and len(argv) > 1:
        print(which(argv[1]))
        return 0
    url = argv[0]
    cv = argv[argv.index("--cv") + 1] if "--cv" in argv else ""
    letter = argv[argv.index("--letter") + 1] if "--letter" in argv else ""
    if not cv:
        print("usage: python tools/submit.py <apply-url> --cv <cv.pdf> [--letter <letter.pdf>] [--dry-run]")
        return 2
    result = run(url, cv, letter, dry_run="--dry-run" in argv)
    print(result)
    return 0 if result in ("ready", "submitted") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

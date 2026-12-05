"""Greenhouse scripted submitter (boards.greenhouse.io, job-boards[.eu].greenhouse.io, and grnhse iframes on company
sites). fill(page, job, submit) -> "ready" | "submitted" | "queued:<reason>" | "unknown-question:<label>".

Covers the standard form: name, email, phone, location, LinkedIn, CV and letter uploads, and required custom text
questions the profile answers. React selects, checkboxes and anything unanswered are reported, not guessed
(quirks.md lists per-company widgets the agent then finishes with ff_inject)."""
from __future__ import annotations

import re
import time

from ats._form import CONFIRM_RX, Job, answer_required, fill_first, upload


def fill(page, job: Job, submit: bool = False) -> str:
    from portal_login import button, captcha, decline_cookies

    try:
        page.wait_for_load_state("domcontentloaded", timeout=30000)
    except Exception:
        pass
    decline_cookies(page)
    apply_btn = button(page, re.compile(r"^\s*(apply|postuler)( (now|for this job|maintenant))?\s*$", re.I))
    if apply_btn is not None:
        apply_btn.click()
        time.sleep(1.5)
    if not fill_first(page, ["#first_name", "input[name='job_application[first_name]']",
                             "input[autocomplete='given-name']"], job.first):
        return "queued:no-greenhouse-form"
    fill_first(page, ["#last_name", "input[name='job_application[last_name]']", "input[autocomplete='family-name']"],
               job.last)
    fill_first(page, ["#email", "input[name='job_application[email]']", "input[type=email]"], job.email)
    fill_first(page, ["#phone", "input[name='job_application[phone]']", "input[type=tel]"], job.phone)
    fill_first(page, ["input[id*='linkedin' i]", "input[aria-label*='LinkedIn' i]"], job.linkedin)
    if not upload(page, ["input[type=file]#resume", "input[type=file][id*='resume' i]", "input[type=file]"], job.cv):
        return "queued:no-cv-upload"
    upload(page, ["input[type=file]#cover_letter", "input[type=file][id*='cover' i]"], job.letter)
    time.sleep(1.0)
    missing = answer_required(page, job)
    if missing:
        return f"unknown-question:{missing[:120]}"
    if captcha(page):
        return "queued:captcha"
    if not submit:
        return "ready"
    btn = button(page, re.compile(r"^\s*(submit( application)?|envoyer( ma candidature)?|postuler)\s*$", re.I))
    if btn is None:
        return "queued:no-submit-button"
    btn.click()
    for _ in range(30):
        time.sleep(1.0)
        if "/confirmation" in page.url:
            return "submitted"
        try:
            if CONFIRM_RX.search(page.inner_text("body", timeout=2000)[:5000]):
                return "submitted"
        except Exception:
            pass
        if captcha(page):
            return "queued:captcha"
    return "queued:no-confirmation"

---
framework_version: 2.0.0
---

# Candidate Profile (pointer)

The candidate's facts live in **one profile per user**: `user/profile.json` (gitignored), shared by every track.
Never write personal data in this file.

- Facts, languages, education, experience, skills: `python tools/user_profile.py show`
- One section: `python tools/user_profile.py show <identity|contact|languages|never_claim|projects|...>`
- Skills that must never be claimed: `python tools/user_profile.py show never_claim`
- Change a fact: `python tools/user_profile.py set <key> <value>` / `add <list> <value>`; check with `validate`.
- New user: `python tools/bootstrap.py init`, then `/setup` fills the profile.

Facts in CVs, letters and forms come only from this profile. A fresh clone runs on `user.example/profile.json`
(placeholder data: [YOUR_EMAIL] until `/setup`).

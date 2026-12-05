---
framework_version: 2.0.0
---

# Screening Answers (pointer)

Form and screening answers live in the user's single profile (`user/profile.json`, key `screening`), shared by every
track: `python tools/user_profile.py show screening`. Scripted submitters (`tools/submit.py`) read the same table.

Rules:
- Answer only from that table and the profile facts (`python tools/user_profile.py show`). Never guess.
- A required question the table does not cover: leave the application unsent, queue it with
  `python tools/app.py queue <row> "<question>"`, and move on. When the user answers, add the row with
  `python tools/user_profile.py add screening "| <question> | <answer> |"` so it is reused.
- Never tick optional marketing consents; required privacy / terms consents may be accepted.

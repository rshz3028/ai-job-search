# talentview: quirks

Read before submitting on talentview. One bullet per finding, dated; add new ones here (`python tools/ats add talentview "..."`).

- Account: register on the apply page (the work inbox, `portal_login.py fill-pw talentview`); required terms box only. Invisible reCAPTCHA did not trigger.
- Google SSO works (2026-11-26, sud-express): "Register with Google" → required terms box → Continue → pick the work inbox → Continue; no password needed. Questionnaire date = calendar popup (real-click today). Filestack: file_upload on hidden file-input → Ajouter → preview → "Sélectionner mon CV" submits. Success: "Votre candidature a été prise en compte".
- Steps: questionnaire (day buttons, date range "From … on …": both fields required, set both to today), video question (pick "Record my video later and upload my CV now", then confirm), CV.
- CV upload is Filestack: click "Upload my CV" by JS, then `file_upload` on the hidden `file-input` ref that appears, click Upload in the Filestack modal, then "Select my CV" in the preview.
- Success: "Your application has been received". A video can be added later from the applicant area.

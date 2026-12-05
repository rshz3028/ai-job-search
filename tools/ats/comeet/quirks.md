# Comeet: quirks

Read before submitting on Comeet. One bullet per finding, dated; add new ones here (`python tools/ats add comeet "..."`).

- Ceva (ceva-ip.com/career/position/<id>, 2026-11-20): form is a Comeet iframe; navigate the tab to the iframe src (comeet.co/jobs/76.005/<id>/apply?token=...). Fields firstName/lastName/email/phone + cv/coverLetter file inputs (file_upload by ref). Invisible reCAPTCHA passed on its own; success text "Your application has been submitted". No account.

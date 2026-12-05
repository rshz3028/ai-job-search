# Teamtailor: quirks

Read before submitting on Teamtailor. One bullet per finding, dated; add new ones here (`python tools/ats add teamtailor "..."`).

- Teamtailor (Emotors recrutement.emotors.com, 2026-11-10): after submit the application is NOT complete until the email-verification link ('Finalisez votre candidature', sent to the work inbox) is opened and 'Check your email address' clicked; confirm by 'Thank you for your application'. Flatchr (Watt & Well): the To Apply button only works via JS click (`button.click()`) under Chrome auto-translate, form at /apply/, success at /apply/success/.
- Aroma-Zone (Teamtailor careers.aroma-zone.com): cashier posting has a REQUIRED video answer: candidate only. Welcome to the Jungle native apply (Le Slip Français) needs a WTTJ login.
- Teamtailor email verification (Emotors, 2026-11-18): the "Vérifiez votre adresse email" link now lands on /connect/login, yet the application is verified: the "Nous avons reçu votre candidature" email arrives within a minute. Confirm by that email, ignore the auto-sent "Connectez-vous" login email.
- Teamtailor (Symbio jobs.symbio-career.one, 2026-11-18): form has a required video-answer question (camera); cannot be automated, so queue for the candidate.
- Teamtailor Ekium (jobs.ekium.eu, 2026-11-21): LinkedIn 'Apply' links to /jobs/<id>-<slug>. Form has 2 custom dropdowns (region, mobility): JS-ticking the hidden radio/checkbox does NOT update the widget; open it with a click and click the visible option (scroll the list first). Success URL /applications/<uuid>/thanks; receipt email arrives at once, no verify step.
- Go straight to `/jobs/<id>/applications/new`: address answer, name, email, phone, file input by `find` ref. Tick required `candidate[consent_given]`, leave `consent_given_future_jobs` unticked, click `[name=commit]`. Success: `/thanks`.

# iCIMS: quirks

Read before submitting on iCIMS. One bullet per finding, dated; add new ones here (`python tools/ats add icims "..."`).

- Schneider (frcareers-se.icims.com): form inside an iframe; NEVER load the iframe src / URLs with login codes (logs out). Upload by adoptNode-ing the iframe file input into the top doc, file_upload, move back + 'change' event. Job step selects: Un stage / 6 mois / Courant (C1). Profile dropdowns need real clicks.
- Schneider iCIMS (2026-11-18): after the email step the login now offers only 'Se connecter avec LinkedIn' for the work inbox → candidate signs in. Goupil (Bourran 47) postings require own car: skip.
- Schneider iCIMS: profile 'Documents additionnels' slot keeps the last letter; click its Delete File button (no confirm dialog) and upload the new letter in the same slot. Address (2) postcode must be filled or the profile step errors.
- Schneider iCIMS: 'Documents additionnels' keeps the last letter; click its Delete File button (no confirm) then upload the new letter in the same slot. Fill Address (2) postcode or the profile step errors.
- Schneider iCIMS: once the profile step is completed, /jobs/<id>/login jumps straight to the questions with the LAST profile CV/letter. Swap documents first via Tableau de bord > 'Mettre à jour mon profil' (move file inputs to top document, file_upload, put back, 'Mettre à jour le profil et terminer'), then open /jobs/<id>/login.
- Schneider iCIMS: postings without job questions submit IMMEDIATELY on opening /jobs/<id>/login once the profile is complete. Always swap profile CV/letter BEFORE opening the job link.

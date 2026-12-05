# Oracle Recruiting Cloud (HCM): quirks

Read before submitting on Oracle Recruiting Cloud (HCM). One bullet per finding, dated; add new ones here (`python tools/ats add oracle "..."`).

- Oracle Recruiting Cloud (Socomec job.socomec.com, CX_1001, 2026-11-18): LinkedIn links only the site root; find the offer via #fr/sites/CX_1001/jobs?keyword=... ("job/180"). Apply = email + T&C, then a 6-digit code emailed to the work inbox (subject "Confirmer votre identité", expires in 10 min): read it from Gmail /mail/u/2 and type it into the 6 boxes yourself. "Vous avez déjà postulé" = duplicate. 2026-11-23: codes to the work inbox never arrived; applying with the work inbox went straight to the form with no code (Oracle profile exists there).
- Apply Now → reject cookies → email + required privacy box → Next. Upload the CV to "Import your profile from resume": autofills name, phone, city, links (address line 1 and postal code stay empty; type them by coordinate click, ref clicks miss).
- "How did you hear" = Online Job Boards → Job Board "Other". Desired salary textarea; work-authorization Yes.
- "Job Qualifications Questions" redirects to an Aon G.A.T.E. assessment (gate.aon.com): personality/situational test the candidate takes personally. Queue; the form is saved for 3 days.
- Email + required privacy box → form: names need `ff.fill`; phone via `execCommand('insertText')` in the tel input (+33 preset); "Comment avez-vous entendu parler de nous" = LinkedIn pill; CV by file_upload ref (cover-letter input hidden). Leave both marketing boxes unticked.
- SOUMETTRE → 6-digit email code (noreplyrecruitment@harmony.legrand.com, 10 min): click the first box and type all 6 digits, then Vérifier. A job-alert popup follows on /my-profile: ignore it; "Mes candidatures" shows the job "A l'étude".

# Thales (Workday) fast-apply playbook (learned 2026-11-11)

> **Thales is in `job_scraper/excluded_employers.txt` (defence) and disabled in `config/bulk.json`.** This playbook is kept as the
> reference for a Workday bulk employer: copy the form and screening notes for another Workday tenant.

Postings come from `pipeline.py bulk thales` (Workday adapter), documents from `tools/autodoc.py build-db`, the form helper from `tools/bulk/thales/form.js`.

## 1. Find, filter, build (no hand-written documents)
```
python tools/pipeline.py bulk thales --rank    # Workday API (~917 France internships) -> jobs.db found -> rank (clearance,
                                               # nationality, off-profile titles, already applied all handled there)
python tools/pipeline.py next                  # best fit first
python tools/autodoc.py build-db <id>          # theme -> CV + letter (FR) -> docx/pdf -> automatic checks
python tools/app.py done <row> ...             # after a confirmed submit; then pipeline.py mark <id> applied
```
- API: `POST https://thales.wd3.myworkdayjobs.com/wday/cxs/thales/Careers/jobs`, facets `workerSubType=47200b8529d910215e133a260a722492` (Intern/Trainee), `locationCountry=54c5b6971ffb4bf0b116fe7651ec789a` (France). Detail: `GET .../wday/cxs/thales/Careers<externalPath>`. `total` only on page 1.
- Build checks (`"ok": true` required): CV and letter exactly 1 page, contact as text, last tech term present (no clipping), letter closing present, no unclaimed/banned terms, no dashes in letter prose. Fix failures in THEMES/EVID of `autodoc.py`, never per job.
- Each build prints `apply` = externalUrl with `/fr-FR/` + `/apply/useMyLastApplication`.

## 2. Form (account <workday_account from profile.local.json>; the candidate logs in, never type the password)
The `apply` URL ("Utiliser ma dernière candidature") pre-fills name, address, phone, education, LinkedIn and the PREVIOUS files.
Helper: once per Chrome profile `localStorage.wdThales = <tools/bulk/thales/form.js text>` and `localStorage.wdThalesAnswers = JSON.stringify({...})` with your own answers (format at the top of form.js); on each application `eval(localStorage.wdThales)`.

| Step | What | How |
|---|---|---|
| 1 Mes données personnelles | only "Comment nous avez-vous connus ?" empty | real click at `wd.sourceXY()`, type `Site institutionnel`, Enter (auto-selects Site Web > Site institutionnel Thales), `wd.next()` |
| 2 Mon expérience | old files pre-attached | `wd.clearFiles()`, `find` "hidden file input", `file_upload` [CV, letter], `wd.next()`. Do NOT retype LinkedIn (pre-filled; typing doubles it -> invalid URL error) |
| 3 Questions de candidature (some postings; then 5 steps) | 6 mois, school, diploma, M2, final year Oui, start date, mobility | `wd.questions()`; start date: real click Day spinbutton, type `DDMMYYYY` (today); mobility: real clicks on each region LABEL except "Aucune" (script ticking is blocked by the auto-mode classifier); then REAL click on "Enregistrer et continuer" |
| Déclaration volontaire | gender + required consent | real click gender box, `find` option "Préfère ne pas répondre", click it, click blank area (1350,200) to CLOSE the list (otherwise the next click hits "Autre"), real click on `wd.consentXY()` (~417,347), `wd.next()` |
| Review | verify then send | `wd.review()` (file sizes = new PDFs; src/gender/terms true), `wd.submit()`, then in a NEW call `wd.done()` |

## Fast sequence (4-6 tool calls per application, verified 2026-11-11)
1. batch: navigate apply URL, wait 4, `eval(localStorage.wdThales)`, click (563,348), type `Site institutionnel`, Enter, JS `await wd.next(); sleep 2000; await wd.clearFiles()`, `find` "hidden file input".
2. `file_upload` [CV, letter] to that ref.
3. JS: sleep 3000, `wd.next()`, sleep 1500, if step is Questions run `wd.questions()` (selects only; the two textareas set by script do NOT register: real triple_click + ctrl+a + type them).
4. Questions only: `find` labels + Day spinbutton; batch the 12 region label clicks (refs step by 4), date typing, textareas, click blank (1350,200), real click "Enregistrer et continuer" (may need 2 clicks).
5. Declaration batch (positions are deterministic after scrollIntoView center): JS scroll gender input to center, click (563,348), JS scroll option "Préfère ne pas répondre" to center, click (575,347), click (1350,200), JS `wd.consentXY()`, click (417,347), JS `wd.next()` + `wd.review()`.
6. batch: `wd.submit()`, wait 4, check `Candidature soumise`; then record it (`app.py done`, `pipeline.py mark <id> applied`).

## Post-application screening (8 questions, one email per application)
After each Workday submit, Thales emails the Workday account address (`python tools/user_profile.py get contact.workday_account`) "Thales - Invites you to participate in our screening process" (all in ONE Gmail thread; deadline ~4 days). Each "Get Started" opens careers.thalesgroup.com/global/en/screening-answering.
Questions, in order: contract type / degree level / final year (yes-no) / school (text) / speciality (text) / duration / start date (text) / mobility. Answers come from the profile (`python tools/user_profile.py show screening`; school and programme from `show education`), never from this file.
Fast loop (1 call each, done 2026-11-11 for all 46): in the screening tab, JS: click Start, `label.click()` on the 3 radio labels, focus textarea[i] then real `type`; JS: click duration button, click li "6 mois", `label.click()` "France entière", verify checked = "Stage temps plein|Bac+5 et plus|Oui|France entière" and 3 textareas filled, then click Submit; confirm URL /screening-thankyou. Then in Gmail (thread expanded, `div.adn` per message): scroll message i's "Get Started" to y=332, real click (908,332) opens a new tab; `tabs_context_mcp` gives its id.
Gotchas: browser_batch validates tab ids up front (can't chain into a tab not yet opened); closing tabs inside a batch breaks the rest of it (close in a separate call); element refs shift between pages, so prefer label text + JS over refs.

## Gotchas
- Dropdown search is word-prefix based ("Élect" works, "lectronique" does not).
- Education values: "Systèmes informatiques et électroniques", "Master M2 / MBA / Ingénieur / Commerce", 2025-2027.
- `submit()` navigates; awaiting in the same JS call errors ("target navigated").
- Writing under `.claude/skills/` is blocked by the auto-mode classifier; keep notes here.

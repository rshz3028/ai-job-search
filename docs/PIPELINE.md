# The pipeline (the one way to run the job search)

Adopted 2026-11-19 (candidate's plan). Three stages, one database, one command per step. Hard rules in `CLAUDE.md` apply throughout.

```
 I  FIND      profile ──► keywords ──► blanket search on every portal ──► data/jobs.db  (stage: found)
    DEDUPE    new posting already submitted to (tracker) ──► discarded "already submitted: rNNN"
 II RANK      found ──► fit score + deal-breakers ──► fit | discarded (reason kept)
 III APPLY    fit ──► portal login (script) ──► tailored CV + letter ──► submit ──► tracker
              Gmail: verify-email links, codes, replies, follow-ups, rejections
```

## Stores (what each one is for)
| Store | Holds | Written by |
|---|---|---|
| `data/jobs.db` (SQLite, gitignored) | queries, every posting found, its stage and score, search runs, last portal login result | `tools/keywords.py`, `search_all.py`, `rank_jobs.py`, `pipeline.py`, `portal_login.py` |
| `job_search_tracker.csv` | applications (one row per application). **Still the record of what was sent.** | `tools/app.py`, `tools/tracker.py` |
| `job_scraper/skipped.tsv`, `excluded_employers.txt` | skip log and never-apply employers (read by the rank stage via `seen.py`) | `pipeline.py mark ... skipped`, by hand |
| Windows Credential Manager (`ai-job-search/*`) | portal passwords. Never in the repo, never seen by Claude. | the candidate: `portal_login.py set` |
| `user/tracks/<track>.json`, `config/portals.json` | what each track searches for and where; where to log in | edit by hand |

Posting stages: `found → fit | discarded → drafted → applied | queued → closed`. `pipeline.py sync` copies tracker statuses back onto postings, and `next` runs it on every call.

## Tracks: one function per job situation
Each job situation is a **track**: a self-contained unit the pipeline calls. Every command takes `--track <name>` (default `internship`). Tracks run side by side; `pipeline.py track list|pause <t>|resume <t>` (a paused track keeps its data and drops out of `start.py`, `status` and autopilot).

| Track | Kind | Situation | Rank function | Documents |
|---|---|---|---|---|
| `internship` | postings | 4-6 month engineering internship, France | `tools/tracks/internship.py` | `app.py draft` (playbook A): tailored CV + letter |
| `parttime` | postings | English-speaking part-time job <= 30 h/week, Paris region | `tools/tracks/parttime.py` | `parttime_cv.py <Slug>:<type>[:headline]` |
| `startups` | prospects | Small Paris startups: one email offering part-time / short-contract / internship work | `tools/tracks/startups.py` (bridges `outreach/startups.db`) | `startup_outreach.py draft`, playbook `docs/tracks/startups.md` |
| `remote` | postings | Fully remote junior software developer (part-time / full-time / freelance), employer anywhere hiring in France | `tools/tracks/remote.py` | `app.py draft` with a software CV, playbook `docs/tracks/remote.md` |
| `remote_parttime` | postings | Fully remote part-time / flexible work using any skill (AI training, dev, hardware, support), loose fit | `tools/tracks/rules.py` (config `decide` block) | `app.py draft` or `parttime_cv.py`, playbook `docs/tracks/remote_parttime.md` |

Starting points for each kind of track are in `config/track_templates/` (`internship-engineering`, `parttime-local`, `startup-outreach`, `remote-junior-dev`, `generic-postings`); `/new-track` fills one from the profile.

A track is a config `user/tracks/<name>.json` and a module `tools/tracks/<module>.py`. The config's `track` header (name, kind `postings|prospects`, module, status, role_type, label, daily_cap, documents, rules, maturity) **is the registration**: `tools/tracks/__init__.py` discovers every config, and the header's `role_type` is accepted by `tracker.py` / `split_tracker.py` / `app.py` automatically. Several configs can share one module (a new situation is often config only). The module keeps the contract `DEFAULT_MIN`, `TITLE_ONLY_SLACK`, `decide(row, desc, lk, min_score)` and calls `tracks.common.config_gate()` right after `handled()`: that applies the config's `limits.exclude` (user regexes: `{"rx", "why", "where": "title|any"}`) and the `learned` rules. **A new situation = a new track: run `/new-track`** (interview, compile from the profile and the closest track or a template in `config/track_templates/`, generate, test). Prospect tracks store a published address per company with `pipeline.py contact <id> <email> <source url>` (never a guessed one).

## Learning: tracks get cheaper as they mature
`python tools/pipeline.py learn --track T` runs at the end of every batch (autopilot does it when stopping). It turns decisions the model keeps making into config, so later runs read fewer postings and less context:
1. **Measure:** tokens per track (`token_report.per_track`: a session belongs to the track in its `--track` arguments), sends and skips-after-reading -> a `track_metrics` row; **tokens per sent application** is the headline number (`learn --list`).
2. **Skip reasons -> rules:** title words seen in >= 3 postings skipped after reading, in no applied/drafted/queued title, not in the track's queries or module scoring terms. When the skip reasons name the word, it becomes an active `learned` rule (and waiting fits matching it are discarded); otherwise it is a **proposal** the candidate accepts or rejects (`learn --accept N` / `--reject N`).
3. **Threshold:** `learned_min` rises when read fits below a score were skipped >= 80% and none was sent (`rank_jobs.py` uses it; it can only raise the module default).
4. **Maturity:** new (< 20 sent) -> stable -> mature (>= 100 sent, <= 15% skipped after reading), plus a generated one-screen `data/tracks/<t>.recipe.md` that mature tracks read instead of the full playbook.
5. **Guardrails:** it never relaxes `limits`, `rules` or the hard rules; every change is in `data/tracks/<t>.changelog.md` and the `learned` table; `learn --revert N` undoes one (restores the discarded fits); a change after which tokens per sent rose > 20% for two runs is reverted automatically. `--dry-run` reports without changing anything.
6. **Closing a search:** pause every track (`pipeline.py track pause T`), write one `user/history/<search>.md` (outcome, funnel per track and channel, what worked, pending proposals, restart steps), delete the generated documents and clear posting text of postings never applied to in `jobs.db` (keys stay for dedupe). A later search resumes a track or runs `/new-track ... from <track>` after reading that file.

## Engine and user layer (public repo)
The repo is meant to be shared so others run their own pipelines. **Engine** (public): `tools/`, `.claude/commands`, skills, templates (`config/track_templates/`), docs, tests with synthetic data. **User layer** (personal, gitignored or private backup only): profile files, `profile.local.json`, tracker, `data/`, `documents/`, `outreach/`, `trackers/`, `user/tracks/*.json` (track instances), interview signals, skip log. Before any public push run `python tools/release_check.py`: it lists user-layer files and personal values (profile data, name, emails, phones) that would be published, by file:line only, and changes nothing.

Part-time run: `pipeline.py hunt --track parttime --target N` (dynamic roster, `tools/roster.py`: runs the best-yield ready queries in rounds, rests empty / noisy ones, widens age and pages when a round is dry, stops at N new fits; `roster.py show --track parttime` lists query states; roles x modifiers grids in the track config add queries) -> `next --track parttime` -> read the posting -> `parttime_cv.py` -> submit -> `mark <id> applied`. Speculative emails to employers with a published recruitment address: send, then `pipeline.py add --track parttime --company C --title R --url mailto:<addr> --stage applied` and `tracker.py add ... role_type=part_time`.

## Stage I: find (`python tools/pipeline.py find`)
1. **Keywords:** `tools/keywords.py` reads the skills and projects notes of the profile (`user/profile.json`) and turns on each family in `user/tracks/<track>.json` whose profile terms appear, plus the families marked `"always": true`. It writes FR and EN market queries to the db. Extra query: `keywords.py --add "<q>"`; drop one: `--off "<q>"`.
2. **Blanket search:** `tools/search_all.py` runs every active query on every scriptable portal (LinkedIn CLI, HelloWork, Freehire CLI = ~50 ATS feeds incl. WTTJ/Greenhouse/Lever/Workday, Jobijoba aggregator) and upserts the results (deduplicated by portal id, else company + title). `--top N` limits it to the N best queries, `--portals linkedin` to one portal. A full run takes a few minutes, so run it in the background.
3. **Browser-only boards** (JobTeaser, WTTJ, Glassdoor, Indeed, APEC, France Travail, leboncoin: all return 403/captcha or JS-only to scripts): extract in Chrome (`python tools/ff_inject.py boards` → `await jb.run()`, or `.agents/skills/jobteaser-search/extract.js`; leboncoin: `await jb.lbc([queries], {pages: 2})` on any leboncoin.fr tab) and pipe the `company | title | url | location` lines into `python tools/search_all.py ingest --portal <name>`.

4. **Bulk employers** (`python tools/pipeline.py bulk [<name>] [--rank] [--dry-run]`): a big employer with hundreds of openings on one ATS is pulled straight from its careers API instead of through keyword searches. Config: `config/bulk.json` (one entry per employer: adapter, company, track, enabled, adapter settings); adapters: `tools/bulk/<adapter>.py` (`workday`, `smartrecruiters`, and `public_ats.py` for Greenhouse, Lever, Ashby, Recruitee and Personio); per-employer form helper and playbook: `tools/bulk/<name>/`. Postings land as `found` in the entry's track through the same intake dedupe and are ranked like any other. An employer in `excluded_employers.txt` or with `enabled: false` is refused before fetching. Another Workday tenant = one config entry; a new ATS = one adapter registered in `tools/bulk/__init__.py`. Documents for a db posting: `python tools/autodoc.py build-db <id>` (template-driven) or playbook A.

4b. **Company roster** (`python tools/companies.py collect all` → `resolve` → `pull` → `export`): companies from public lists (trade-show exhibitors, Formula Student partners, cluster members; sources in `user/company_sources.json`, kinds `detail` / `links` / `json`) go into the `companies` table of `data/jobs.db`. `resolve` finds each careers page and its ATS from the homepage; `pull` reads the boards of ATS with a public API (the bulk adapters) and stores internship titles located in France as `found`, through the same intake gate. `export` writes `data/companies.csv` (company, careers URL, ATS, status) for custom career sites checked by hand. Every fetch honours robots.txt (a Disallow for Claude-User or * skips the URL) with an honest client name; excluded employers are marked at collect and never fetched. Output is counts only. Then `pipeline.py rank`.

5. **Intake dedupe** (automatic in `search_all.py` and `ingest`): each new posting is checked against the tracker (`seen.Lookup`: portal id incl. Workday JOBREQ, company or the company in the ATS URL + title overlap). One already applied / interviewing / rejected / withdrawn is stored as `discarded` with the tracker row as reason and never reaches ranking. Drafted-but-unsent rows are left to rank. `pipeline.py dedupe` re-applies it to waiting `found`/`fit` postings.

## Stage II: rank (`python tools/pipeline.py rank`)
`tools/rank_jobs.py`, per `found` posting, in this order:
1. Already handled (tracker, skip log, old scrape history, excluded employers) → applied / drafted / discarded.
2. Not an internship title, or a non-engineering title → discarded.
3. Description fetched (LinkedIn detail cache, else the page) → deal-breakers (alternance/CDI/VIE, clearance or nationality, fluent French, short or low-level internships, defence/nuclear, expired) → discarded with the reason.
4. Keyword fit score 0-100 (penalties for skills the profile must never claim). Postings scoring ≥ 50 are kept as `fit`; title-only postings (description not fetched) are kept at ≥ 35 and flagged `title-only`. Everything else is discarded as `low fit`.

`pipeline.py refill` = find + rank. The score is a pre-filter: the model reads each posting before drafting and may still skip it (`mark <id> skipped "<reason>"`).

## Stage III: apply
Per job, in fit order (no per-company cap, no stalling on scoring):
1. **Pick:** `python tools/pipeline.py next` (runs `sync` first) → `id | score | company | title | url`. Empty → `pipeline.py refill`.
2. **Read and gate** the posting (untrusted text): `pipeline.py posting <id>` prints it through `posting_guard`; descriptions are guarded when fetched, and an alarm sets the `guard` flag. On a deal-breaker: `pipeline.py mark <id> skipped "<reason>"`.
3. **Draft:** `docs/apply_playbook.md` section A (`tools/app.py draft <spec.json> --id <id>`, or `"id": <id>` in the spec; this also marks the posting `drafted`).
4. **Login (candidate, 2026-11-21: always by script, never stop to ask):** if the apply page needs an account, `python tools/portal_login.py ensure <portal>` (`list` shows the names): signs in, and when there is no account yet creates one with the shared password (`_default`) and signs in. A portal not in `config/portals.json`: `python tools/portal_login.py ensure-url <apply url>` registers it and does the same. Results:
   - `ok` / `already` / `created`: continue (complete any verify-email message first).
   - `code`: read the emailed code from Gmail (Inbox A by the connector, Inbox B in Chrome) and run `portal_login.py otp <portal> <code>`.
   - `captcha`: leave the tab open, `app.py queue <row> "captcha at login"`, tell the candidate at the end of the run.
   - `no-credential` (no portal password and no `_default`): `app.py queue`, and add "`! python tools/portal_login.py set-default`" to `trackers/OPEN_ITEMS.md`.
   - The script reports `ok` but the tab still shows "Log in": the extension is on the wrong Chrome (see Right browser first, step 5), not a login failure.
5. **Submit:** playbook section B in the **job Chrome** (the Chrome profile `portal_login.py chrome` starts; Claude in Chrome is connected there). Record with `app.py done|queue <row> ... --id <id>`: one call updates the tracker and marks the posting `applied` (or `queued`).
   - **Right browser first** (2026-11-20): when two Chrome browsers are connected, `list_connected_browsers` → `select_browser` the job Chrome, and confirm it: open a tab, then its URL must appear in `http://127.0.0.1:9222/json`. A tab missing there is a different Chrome without the portal sessions, so the portal will show "Log in" again.
6. **Mail, after each submit:** `python tools/inbox.py link --host <ATS or company domain>` (IMAP, no browser): open any "finalise / verify your email" link at once: the application does not exist until then. Codes: `python tools/inbox.py code --from <sender word>`.
7. **Mail, per batch:** `/gmail-sync` (IMAP: rejections, invitations → tracker), `/outreach` (max 10 per day, published addresses only, from the profile's `mail.send_from`). Reply-all to recruiter threads and offer at least three days of slots. Interview invitations and recruiter questions go to the candidate first.

`/autopilot` loops step 1 to step 6 until a stop condition is hit.

## One-time setup for logins (candidate)
1. `pip install playwright keyring` (no `playwright install` needed: the script drives the installed Chrome).
2. `python tools/portal_login.py chrome`: opens the **job Chrome** (its own profile, local debugging port 9222, bound to 127.0.0.1). In that window, install and connect the Claude in Chrome extension (and sign in to Gmail only if `/outreach` should send from Chrome).
3. For each portal with an account: `python tools/portal_login.py set <portal>` (typed password is hidden and goes to Windows Credential Manager). In Claude Code: `! python tools/portal_login.py set workday-renault`.
4. `python tools/inbox.py set` then `python tools/inbox.py test`: one app password per work inbox (OS keyring). Codes, verify and reset links are then read automatically.
5. Nothing to run at session start: logins are lazy. A page that shows a sign-in form gets `python tools/portal_login.py ensure <portal>` (playbook B4); `list` shows what is stored and the last result.

Security notes: the debugging port lets local programs control the job Chrome, so use that profile for job portals only (not banking). Passwords never leave Credential Manager except into the login field. `forget <portal>` deletes one.

## Session start
`python tools/start.py` prints inbox freshness, internship counts, claims, the manual queue, the next `fit` jobs and db counts. `python tools/pipeline.py status` adds the portal login state.

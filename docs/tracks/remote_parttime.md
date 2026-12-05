# Track `remote_parttime`: fully remote part-time / flexible work, any skill (kind postings)

Fully remote part-time, flexible-hours and task-based work that uses any skill in the profile: AI training and LLM
evaluation (coding, STEM, profile languages), software / embedded / QA, hardware design, CAD/3D, technical writing,
English support and data work. Config-only track (`"module": "rules"`); fit is deliberately loose. Counted in the
tracker as `role_type=remote_parttime`.

## Flow
1. `python tools/pipeline.py refill --track remote_parttime`, then `python tools/pipeline.py next --track remote_parttime`.
2. **Gate the posting** before drafting:
   - fully remote, open to a France resident (no country lock, no local work authorization other than France/EU);
   - not senior / management, no 5+ years asked; no full-time title, no internship or alternance;
   - shared rules: no defence / nuclear / clearance, no fluent-French requirement, no teaching or childcare;
   - **legitimacy:** AI-training and annotation boards attract fake listings. Skip postings that ask for a fee,
     ID documents or bank details before an offer, or that point to a site that differs from the employer's own
     (verify the company from an independent source: rule 6). One posting per company per batch when the same
     company floods results.
   - **contractor / freelance** (flag `freelance: decide later`): accepted (candidate 2026-12-05); apply like any
     other role. AI-training marketplaces usually take a profile + CV upload and an assessment instead of a letter.
3. **Draft** (salaried or employer-of-record roles):
   - software / AI / hardware roles: `python tools/app.py draft <spec.json> --id <id>` (playbook A), English CV,
     headline from the posting; lead with the matching project (Python / Claude Code agentic projects for AI and
     LLM work, embedded / PCB projects for hardware). Facts only from the profile; nothing from `never_claim`.
   - support / data-entry / VA roles: `python tools/parttime_cv.py <Slug>:<type>[:headline]` (closest type).
   - letter: "available immediately", no "convention de stage", no permit or end date. Many platforms (AI-training
     marketplaces) take a profile or a form instead of a letter: fill the form only.
4. **Submit** with playbook B. Questions with no stored answer (hourly rate, tax/VAT status, weekly hours beyond
   the permit, country work authorization) -> `app.py queue <row> "<question>" --id <id>`.
5. **Record:** `app.py done <row> ... --id <id>`.

## Hours
No hours gate in ranking (candidate 2026-12-05: they track the student-permit hours themselves).

# Track `remote`: fully remote junior software development (kind postings)

Part-time, full-time (CDD/CDI) and freelance/contract developer roles, **fully remote**, employer anywhere that can
hire someone living in France. Internships and alternance stay in the `internship` track. Applications are counted
separately in the tracker (`role_type=remote_dev`; `start.py` and `tracker.py stats` show it on its own line).

## Flow
1. `python tools/pipeline.py refill --track remote` (LinkedIn with the remote filter, location France; freehire with
   `--remote remote --region global,eu`, any country). `python tools/pipeline.py next --track remote`.
2. **Gate the posting** before drafting (rank works on titles for most freehire rows):
   - fully remote (no office days, no "hybrid"), open to a France resident (no "US only", "must reside in ...",
     W-2, local work authorization other than France/EU);
   - junior: at most ~3 years asked; no senior / lead titles;
   - stack: Python, C/C++, Linux, Git, Docker, SQL, pytest, LLM / Claude API, OpenCV, ROS2. A posting built on a
     stack the profile never claims (JavaScript/TypeScript, Go, Rust, C#, Java-only) is skipped:
     `pipeline.py mark <id> skipped "<stack>"`;
   - shared rules: no defence / nuclear / clearance, no fluent-French requirement.
3. **Draft** with `python tools/app.py draft <spec.json> --id <id>` (playbook A), with these differences:
   - **CV (English unless the posting is French):** headline "Junior Software Engineer (Python / C++)" or the posting's
     title; profile leads with software: Python and C++ programs, Linux, Git, testing, and the agentic projects
     (Multi-Agent Job-Application System, Agentic AI Video Pipeline, "built with Claude Code") when the posting is
     about Python / automation / LLMs. Embedded projects (Dual-IMU C++ app, ROS2 navigation, K210 fault-detection
     pipeline) for C++ / embedded / vision roles. Sidebar skills: posting's languages and tools first. Facts only from
     `01-candidate-profile.md`; never JavaScript/Go/Rust/C#, RAG, Jira/Scrum.
   - **Letter:** paragraph 1 names the role and says "available immediately"; **no "convention de stage"** (this
     is not an internship) and no permit or end date. Paragraph 2: 2-3 evidence sentences tied to the stack.
     Mention remote work only as fact (comfortable working asynchronously in English across time zones is fine
     only if the posting asks; never invent remote experience).
   - `"role_type"` is filled from the track; do not set `internship`.
4. **Submit** with playbook B. Screening answers from `10-screening-answers.md`. Questions with no stored answer
   (salary expectation in a foreign currency, "are you authorized to work in <country>", contractor entity / VAT
   number, hours available per week beyond the permit) -> `app.py queue <row> "<question>" --id <id>`.
5. **Record:** `app.py done <row> ...  --id <id>`.

## Work authorization (candidate decision 2026-11-29)
The candidate accepted part-time, full-time and freelance remote roles for this track. Freelance / invoicing roles
are drafted only where the posting is a salaried contract or an employer-of-record contract until the candidate
confirms self-employment is allowed on their permit (same open question as the `startups` track `offer` flags):
queue freelance-only postings with reason "freelance: permit check".

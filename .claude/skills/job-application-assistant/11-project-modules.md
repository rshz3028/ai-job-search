---
framework_version: 2.0.0
---

# Project Modules: choosing projects per application

The user's real projects are split into **modules** (one aspect each) in the profile (`user/profile.json`, key
`projects`): `python tools/user_profile.py show modules` prints every parent, its modules, and the user's own
`module_rules` (default mixes per role family, claim limits). Those personal rules win over the defaults below.

## Default rules
1. **4 project entries** on a one-page CV; 3 if the page overflows.
2. **Drop whole projects that do not help** the posting.
3. **At most 2 modules from the same project**, and they must not repeat each other's content.
4. **Lead with the module closest to the posting.** Titles come from `titles_en`/`titles_fr`, or are reworded with the
   posting's term only when that term truly describes the work (03-writing-style.md, "Reframing boundaries").
5. **Each module keeps its project's dates and origin line** (`sub_en`/`sub_fr`), so two modules from one project show
   the same origin: never present them as separate jobs. Keep the entry title short enough not to wrap into the dates.
6. **No new facts.** Text may be shortened or reordered; numbers, tools and results come only from the profile.
7. The cover letter may name module-level work; it must not contradict the CV titles.

## Interview note
Two CV entries from one project are honest when the candidate says they belong to the same project if asked. Prepare
one STAR story per module used.

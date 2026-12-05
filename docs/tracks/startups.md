# Track `startups`: speculative outreach to small companies (kind prospects)

A target is a **company**, not a posting. One short email per company, to an address the company itself published.

## Flow
1. **Collect and draft** (outside jobs.db, in `outreach/startups.db`): `python tools/startup_outreach.py collect --source yc|seeds`, `register --dept 75` (French company register), `crawl` (published addresses on the company's own pages only, robots respected), `people` (founder names on the company's pages), `draft`.
2. **Bridge and rank:** `python tools/pipeline.py refill --track startups` copies drafted companies with a published address into `data/jobs.db` and ranks them (`tools/tracks/startups.py`: excluded and already-contacted companies, defence/clearance, more than `limits.max_employees`, outside `limits.location_rx`, sector score from `sectors`).
3. **Pick:** `python tools/pipeline.py next --track startups --limit 10`. The email text for a company: `python tools/startup_outreach.py next --n 10` (subject, body, attachment hash), matched by company name.
4. **Check before sending** (each one):
   - the address is the one shown with its source page (`contact_source`); never a guessed or pattern-built address; HR-only inboxes are skipped;
   - the body offers only what the config `offer` block allows. While `freelance_invoicing` is false, there is no per-task invoicing, commission or "paid trial task" wording (the draft builder enforces this; re-draft after changing the flags);
   - no "bilingual", no graduation or end date, English unless the company's site is French-only;
   - the daily cap (`track.daily_cap`, shared with `/outreach`: `startup_outreach.py next` prints `sent_today`).
5. **Send** from the work address with the Gmail connector, CV attached.
6. **Record:** `python tools/startup_outreach.py mark <outreach id> sent --msg <message id>` (writes the outreach log) and `python tools/pipeline.py mark <jobs.db id> applied`. A bounce: `mark <outreach id> bounced` (it falls back to the company's published generic address if there is one).
7. **Follow up** once after 7 days with no reply; never a third message.

## Offer flags (config `offer`)
`internship`, `part_time`, `short_contract`: forms of paid work the email may propose. `freelance_invoicing` and `commission`: off until the candidate confirms that their work authorization allows self-employment (on a student residence permit this usually needs the student-entrepreneur status). Changing them is the candidate's decision, never the learn loop's.

## Learning
`python tools/pipeline.py learn --track startups` after each batch: skip reasons become rules, and the recipe in `data/tracks/startups.recipe.md` shortens the context once the track matures.

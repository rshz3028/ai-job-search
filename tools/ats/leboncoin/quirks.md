# leboncoin: quirks

Read before submitting on leboncoin. One bullet per finding, dated; add new ones here (`python tools/ats add leboncoin "..."`).

- Scripts get 403 (DataDome) on search and ad pages; use the job Chrome. Many interim-agency ads (Synergie, Randstad, Manpower, Domino RH, DLSI, Crit/Aerocontact) are imports that redirect to the agency's own posting.
- Chrome auto-translates the page: never read card text. `jb.lbc([...])` reads the `__NEXT_DATA__` JSON of fetched search pages (subject, owner.name, location.city, attribute `jobcontract`), Paris + 30 km by default.
- The javascript tool truncates output at about 1 KB: render the lines into a `<pre translate="no">` and read them with get_page_text. A fetch to 127.0.0.1 or a clipboard write triggers a Chrome permission prompt: don't.
- Ingest: `search_all.py ingest --portal leboncoin --track parttime`. Descriptions can't be fetched by rank, so these rows are scored on the title only.
- Ad apply buttons: "Postuler" goes through `api.leboncoin.fr/api/goto/<x>` to the agency's own posting (apply there). "Postuler en 1 clic" needs a leboncoin account: `portal_login.py ensure-url` returned form-not-found on auth.leboncoin.fr, so queue those (candidate logs in once).
- Ad text: `#__NEXT_DATA__` → `props.pageProps.ad.body`.

# Flatchr: quirks

Read before submitting on Flatchr. One bullet per finding, dated; add new ones here (`python tools/ats add flatchr "..."`).

- Flatchr (HGH): no account; fields re-render under Chrome auto-translate → refill + re-check right before submit; letter pasted as text.
- careers.flatchr.io (OKKO, 2026-11-06) bounced back to the previous page for the extension; leave Flatchr apps to the candidate if this repeats.
- Flatchr (Café Oz, careers.flatchr.io/en/company/groupecafeoz): `javascript_tool` refuses these pages ("unparseable URL"), so use `find` + `form_input`; phone must be typed with real clicks (form_input leaves it empty). Some offers add a free-text availability question and a Yes/No night-shift dropdown (real clicks). Success = `/apply/success/`.

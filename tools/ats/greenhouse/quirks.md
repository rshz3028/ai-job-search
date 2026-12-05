# Greenhouse: quirks

Read before submitting on Greenhouse. One bullet per finding, dated; add new ones here (`python tools/ats add greenhouse "..."`).

- Joe & The Juice France (Greenhouse board jjfr): Paris "Job Pool" posting; javascript_tool works, so tick stores/days checkboxes by label; React selects: click + type "Yes" + Enter; leave the 183-day retention box unticked; success = /confirmation.
- JD Sports France (Greenhouse eu board jdsportsfr, 2026-11-25): 3 file inputs: CV, cover letter, then an optional 'CV en anglais' slot (find's first 'Joindre' hit may be that one: upload to the first input). React selects: click, then click the visible '[class*=select__option]' (role=option lists the phone-country menu). SMS/Email = required data-use consent (Oui), GDPR = 'Reconnaître/ Accepter'. Success = /confirmation.

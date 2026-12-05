# France Travail: quirks

Read before submitting on France Travail. One bullet per finding, dated; add new ones here (`python tools/ats add francetravail "..."`).

- France Travail (candidat.francetravail.fr, 2026-11-26): LinkedIn 'Apply on company website' for many restaurant offers lands here. 'Postuler' needs a France Travail candidate account (none in portal_login) and shows 'Expérience exigée'; first try gave 'Service indisponible'. Queue (or skip if experience required).
  - 2026-11-27: candidate account now exists (the work inbox, `_default` password in Credential Manager). The skills profile is filled from the CV analyzer, with sought jobs dishwasher, kitchen assistant and cleaning agent (warehouse worker and fast-food team member still to add; max 5), unskilled, 60 min from home.
  - Apply flow: offer page 'Postuler' → 'Envoyer ma candidature' → `/candidature/postulerenligne/<offerId>`. Upload the CV through the hidden file input, type a file title and click Validate. The letter textarea holds at most 1500 characters. The `confirmcoordonnees` checkbox needs a coordinate click. Re-find the Send button after errors clear. Success shows 'Application submitted'.
  - The site is browser-translated (English labels). Click by ref (find → scroll_to → click); coordinate clicks often only scroll. Native selects take English labels ('September'). In the sought-job form, autocomplete options sit below the fold: scroll 3 ticks, then click the option.
  - 2026-11-28, fast path (French UI): go straight to `/candidature/postulerenligne/<offerId>`. Then:
    1. `find` the hidden file-input (re-find if only the letter box shows; the page is still loading) and `file_upload` to it.
    2. Wait 2 s, then `find` "Valider", scroll_to it and click it by ref. A JS click does not work: the old CV stays selected. Check that the checked radio is the new CV.
    3. Set the letter with the native value setter on `#lettre-motivation`.
    4. scroll_to the `confirmcoordonnees` checkbox and click (253,337).
    5. Click Envoyer at (1253,455), or at (1253,428) when there is no "sera envoyée au recruteur" line.
    6. Success shows "Candidature transmise". An offer page showing "offreindisponible" means the offer was withdrawn.
    - Login is by `portal_login.py login francetravail`. The profile still shows a Rouen address and no phone number; the candidate should update them.

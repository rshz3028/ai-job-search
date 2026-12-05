# Site notes (company career sites without a shared ATS)

ATS behaviour lives in `tools/ats/<ats>/quirks.md`: `python tools/ats quirks <apply URL or ATS name>` prints the ATS entry plus the matching lines below. Add company-site findings here, one bullet per site, dated.

- Stellantis (jobs.groupe-psa.com): account; ONE CV slot only; max 3 cover letters (full). "Send" needs two clicks.
- SII form: go straight to `/fr-FR/job-application/<id>`; tick consent via JS (clicking its label navigates away). Its search lists ~6 internships at a time; good no-account source.
- Decathlon joinus.decathlon.fr (2026-11-15): no account. Privacy checkbox (real click) in a consent iframe, then 'Postuler sans CV' opens the form; the contact card needs the pencil button, then Save. Questionnaire and final page are textareas: JS value setting fills them, but the final page's validator only counts a field after a real keystroke in it (click it, then End, space, Backspace). Required: preferred name, pronouns, sport connection, data-consent Yes. CV upload via the hidden file input, then 'Define as CV'. Success = /candidature/<id>/4 'successfully submitted'.
- Orange (orange.jobs, 2026-11-16): no account needed; one-page form (CV, civility, name, email, phone, place, required consent), no letter field. Attaching the CV fires a native `alert()` that freezes the tab: before `file_upload`, run `window.alert=()=>{}; window.confirm=()=>true`. After Submit the page takes ~15 s before `/applythankyou` (the URL carries `jobApplicationId`). Site search takes one keyword at a time (`/fr/fr/search-results?keywords=robot`).
- Gmail compose (view=cm): `innerHTML` is blocked by TrustedTypes; set the body with `focus()` + `execCommand('insertText')`. File input ref stays the same across compose pages.
- frogpubs.com staff application: no account, but reCAPTCHA before Submit (candidate). Fat Tire Tours Paris: Typeform asks for a passport scan (candidate). Beds & Bars (St Christopher's): talosats ATS, no Paris jobs on 2026-11-17.
- The Game escape game: recruiting address on thegame-france.com/fr/recrutement; posting asks for a short sincere email rather than a generic letter.
- nos-recrutements.fr (ZEPLUG/Tohmo, 2026-11-18): no account; modal with name, email, phone, CV + letter file inputs (file_upload works directly), one required consent; Submit → 'Congratulation!' modal. Real typing works.
- Stellantis (2026-11-18 update): the single CV CAN be replaced: My attachments (/mon-compte/mes-pieces-jointes.aspx) > 'Edit the attachment' > file input 'Your CV' + rename > Edit. Letter: on the application form fill 'Attachment name', file_upload, 'Add a cover letter' (it auto-selects); set CV select index 1. 'Send' once worked. Success: 'Your application for the position has been successfully submitted.'
- Stellantis limits (2026-11-18): once the CV is used in an application its Edit link disappears (locked), and letters used cannot be deleted; max 3 letters, now full. Further Stellantis applications reuse the stored CV + an existing letter, or need the candidate to free slots.
- Stellantis reuse (candidate 2026-11-18): when slots are full, reuse the closest existing letter; apply form URL = /mon-compte/ma-candidature-pour-<slug>_<id>.aspx, select CV + letter by option text, Send once.
- carrieres.<company>.com '/fr/annonce/<id>' career sites (RATP Dev Lyon, 2026-11-18): 'Postuler' opens a modal whose form is a same-origin iframe (/fr/consent?jobAdId=...); navigate the tab to the iframe src, tick the data charter, file_upload the CV on the hidden input (it pre-fills the profile). Step 2: fill address + postal code, click Save before 'Suivant/Following'. Step 3: 'Add a file' for the letter, then 'Submit my application'. No account.

## jobs.ortec-group.com (Ortec Group own site, 2026-11-21)
- No account. 'Apply to the offer' opens a modal: Firstname, Lastname, Email, Phone, CV file, Motivation letter file (hidden input, file_upload by ref works), required checkbox 'By sending my application, I declare...personal data' (ff.consent misses it: tick with ff.fill). Cookie banner: 'Deny all cookies'. Success: modal text 'Your application was successfully sent'.

## careers.lacoste.com (MF Brands ATS, 2026-11-23)
- No account. 'To apply' opens a modal holding a same-origin iframe (/fr/consent?...): find/file_upload cannot reach inside it, so navigate the tab to the iframe src (location.href = iframe.src), tick the required data-charter box, then file_upload the CV on the 'Import your CV' hidden file input. Cookie banner: 'Continue without agreeing'.
- The CV parser invents data: open-ended "since" dates (a past job shown as current), French 'Good knowledge', MSc marked 'Diploma obtained', and missing address/postal code/profile title. Fix each with the entry's pencil button (button.modify) and set React selects via .value plus a change event. Then 'Following' -> optional note + attachments page -> 'Submit my application' -> '/candidature/<id>/4' 'successfully submitted'.

## Centre Services (emploi.centreservices.fr/offre?id=N)
- LinkedIn "Apply" lands on `offre?id=N`. Plain form: prenom, name, cp, ville, mail, phone, uploadCV, button "Continuer".
- The form silently does nothing until the cookie banner's "J'accepte" is clicked (banner says cookies are required to fill the form). No on-page confirmation: success = POST `nation.centreservices.fr/.../ajax-recrutement.php` 200 (check with read_network_requests). Invisible reCAPTCHA passes on a real click. Update 2026-11-25: no banner showed; a real click on 'Continuer' now shows an on-page 'Merci / Votre demande a été transmise' panel.

## Hosco (hosco.com/en/jobs/...)
- LinkedIn "Apply" goes via easyapply.jobs to the Hosco posting; "Apply Now" and "Log in" both link to `/en/signup` when signed out (`/en/login` is a 404).
- Sign-up: student/professional toggle, name, email, password (12+ chars), required T&C box, plus Google/Facebook SSO. The Google SSO popup opens outside the controllable tab group, and the `generic` portal_login preset reports form-not-found. Until a preset exists, queue for the candidate.
- jobs.vinci.com (VINCI Energies, 2026-11-23): no account; Apply opens a modal (name, email, disability Yes/No radio, CV + optional letter file inputs ≤512 KB each, required hidden privacy checkbox #infos3rd: click its label via JS). Submit shows 'Sending data' ~10 s, then 'YOUR APPLICATION HAS BEEN REGISTERED!'. Dismiss the cookie modal first ('Continue without accepting').

## Wink (apply.wink-lab.com, LinkedIn "Apply on company website")
- No account: name, email, CV, one required processing consent (leave "futures opportunités" unticked). Click "Postuler maintenant" to open the form.
- The consent is a Radix button[role=checkbox] beside a hidden input: a JS click on the input does not register ("Votre candidature est incomplète"); real-click the button ref. Success: "Votre candidature a été envoyée !".

## Interim agencies (2026-11-28)
- Synergie (synergie.fr): Postuler → "Votre CV" modal → /candidature. Upload CV, type first/last name, email twice, phone as national digits (the +33 prefix is preset; typing +33 mangles it), pick the city option for the profile town, tick privacy only (no account, no marketing) → Postuler. Success: /candidature/confirmation "Votre candidature a bien été envoyée".
- MisterTemp / Lynx RH (app.lynx-rh.com): accounts exist for both emails, but the stored password was rejected (needs a reset by the candidate). portals.json `lynx-rh` login_url is a job page, so `login`/`ensure` falsely report "already": check the page for a sign-in form.

## lindustrie-recrute.fr (UIMM)
- No standalone signup (registration starts with a CV upload; `portal_login.py signup` finds no form). Apply flow: "Avec mon CV" -> upload CV + paste letter -> step 2 is a combined registration form (nom/prénom/email, métiers multi-select, "Lieu de travail souhaité" autocomplete: type a city, click the suggestion; consent[] = service-use consent and cgu, both OK to tick). Password: `portal_login.py fill-pw lindustrie-recrute`. VALIDER -> recap page -> ENVOYER -> "Votre candidature a été envoyée". The optional profile questionnaire afterwards can be skipped.
- EREMS (erems.flatchr.io, Flatchr): no account; one page, react-select Oui/Non questions (click option id react-select-N-option-0), CV upload only, letter pasted in required comment field; success URL ends /apply/success/ (2026-12-02).

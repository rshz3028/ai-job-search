# SmartRecruiters: quirks

Read before submitting on SmartRecruiters. One bullet per finding, dated; add new ones here (`python tools/ats add smartrecruiters "..."`).

- SII (sii-group.com), Dover (HyLight), SmartRecruiters (Netatmo), Tally (Revolty): no account, CV only → paste letter in message box.
- SmartRecruiters oneclick form (Somfy, 2026-11-09): CV goes in the lower "resume" dropzone, because the top "Apply easily" autofill turns projects into broken experience cards. File inputs sit in shadow DOM: move the input to body, file_upload, move back. Do not dispatch an extra 'change' on "Other attachments" (it attaches twice). Fill city and phone by real typing.
- SmartRecruiters UTAC (2026-11-18): screening page has required salary dropdowns from 30-40 KEUR (no student/internship option): queue for the candidate.
- SmartRecruiters Somfy screening (2026-11-20): optional mobility (Locale/Régionale/Internationale/Pas de mobilité: no national option, left blank), availability 'immédiate', required source + 'autorisé à travailler' (Oui) + 'CDI Somfy' (Non), required privacy box; leave the communities box unticked. The oneclick URL by job id errors: open the job page and click 'Je suis intéressé(e)'.
- SmartRecruiters Stäubli (2026-12-02): screening page fields sit in shadow DOM (find/get_page_text miss them). 'Travaillez-vous chez Stäubli', 'D'où connaissez-vous', civilité are comboboxes: real-click the input and pick the option by coordinates (option text is not in the DOM). Required free text: apport, motivations, diplôme, école, période de stage. Civilité offers 'Je ne souhaite pas répondre'.

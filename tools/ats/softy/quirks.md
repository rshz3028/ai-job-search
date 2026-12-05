# Softy: quirks

Read before submitting on Softy. One bullet per finding, dated; add new ones here (`python tools/ats add softy "..."`).

- Softy (*.softy.pro, e.g. CLS): CV upload is parsed and pre-fills name/email (do not type on top: ctrl+a first). Required T&C checkbox only. After Send, step 2 asks for the cover letter: one shared hidden file input; patch HTMLInputElement.prototype.click to swallow the picker, click the 'Cover letter ... Download' button (sets the slot), then file_upload to that input. Success: 'Application sent'.

# LinkedIn Easy Apply: quirks

Read before submitting on LinkedIn Easy Apply. One bullet per finding, dated; add new ones here (`python tools/ats add linkedin "..."`).

- LinkedIn Easy Apply: LinkedIn wipes localStorage/sessionStorage, but window functions survive SPA navigation (history.pushState + popstate). Upload the CV by patching HTMLInputElement.prototype.click to capture the file input. The user approved ticking REQUIRED privacy-notice consents only (2026-11-07). The auto-mode classifier blocked one bulk batch on 2026-11-07.
- Easy Apply dialog now lives in a shadow root: document.querySelector misses it; use find refs. Upload: patch HTMLInputElement.prototype.click to capture the file input and make it visible, then find 'file-input' gives a ref for file_upload (2026-12-02). (2026-12-02)

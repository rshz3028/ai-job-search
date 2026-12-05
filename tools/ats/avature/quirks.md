# Avature: quirks

Read before submitting on Avature. One bullet per finding, dated; add new ones here (`python tools/ats add avature "..."`).

- Siemens jobs.siemens.com (Avature, externaljobs): account the work inbox exists (2026-11-21); `portal_login.py login avature-siemens` works. New account: Apply -> 'Upload file' with the CV -> Register form (select2 fields need real clicks + typing; `portal_login.py fill-pw avature-siemens` for both password fields) -> verify link mailed from <address>. Apply flow once signed in: JobDetail/<id> -> Apply -> profile prefilled (replace CV + cover letter via the two file inputs) -> Continue -> Global questions (declaration checkbox, eligible Yes, min annual salary 7200, currency EUR typed; leave PwC unticked) -> Job-specific (enrolled in France Yes, Master Degree, grad 2027) -> Submit -> Success?folderId=<id>. Find ids with SearchJobs/<keyword>. CV parser invents skills: check the skills list on first use.

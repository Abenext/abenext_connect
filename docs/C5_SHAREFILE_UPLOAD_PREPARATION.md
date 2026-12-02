# C5 upload preparation and scheduling configuration

Administrator selects current authorized ShareFile mapping, explicit customer
ownership and an independently approved original in customer private storage.
Validate frozen review checksum, local bytes and current folder listing. A
partial inventory or same-name item blocks preparation. Store immutable
mapping-scoped blocked upload plan, no upload URL or token stored.
Standard multipart Filedata transport primitive, overwrite=false, no resume,
exact approved public storage host, no OAuth token forwarding. It is not
called by any public API or job. Acknowledgement is not verified completion;
future dispatcher must durably fence unknown outcomes before POST and perform
read-back checksum verification, no blind retry. Runtime provider behavior
not verified. Official docs https://api.sharefile.com/html/docs/Items.html
Upload File section. Same-name conflict can occur after preparation; fresh
preconditions will be required for future dispatch.

Save requested company-wise direction and interval (Manual, 15/30 minutes,
Hourly, Daily). Scope changes invalidate requested settings. No scheduler
hook or active job is enabled, and effective_enabled is always false until
central contract, dispatch and provider tests exist. Existing read-only
import unaffected. No remote writes, overwrite, deletion or licence bypass.
New source tests cover pure preparation and scheduling rules; Frappe runtime
tests remain required.

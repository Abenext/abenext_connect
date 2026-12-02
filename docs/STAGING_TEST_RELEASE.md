# Staging diagnostic release — not commercial production

All code is committed, but offline CI is not a Frappe or provider runtime
test. Use an isolated staging site and backed-up test QuickBooks company.
No production write connection, external AI call, automatic file transfer
or public upload is authorized in this build.

Before updating an installed app:
1. Record site name, app branch, SHA and git status; stop if dirty.
2. Back up database plus public/private files, and separately verify
   backup/restore of private/abenext-connect-originals.
3. Fetch origin/upstream and inspect exact approved commit. Do not reset
   local changes or use a forced checkout. Pull with --ff-only only when
   local branch is an ancestor of the approved main commit.
4. bench --site SITE migrate; bench build --app abenext_connect;
   bench --site SITE clear-cache; bench restart.
5. Verify /connect, /connect-customers, /connect-quickbooks,
   /connect-desktop, /connect-online, /connect-masters,
   /connect-master-sync, /connect-document-review, /connect-sharefile,
   /connect-accounting-approvals and /connect-client.
6. Test authorized read-only QBWC company verification and master snapshot;
   Online sandbox OAuth and snapshot; independent approval; ShareFile
   authorized read-only folder/import; private originals and scanner.
7. Verify denied cross-company/customer requests, expired credentials,
   revoked grants, same-name conflict, stale versions and unknown outcome.
   Customer portal login must remain blocked after authentication until
   central grants are real. Do not set verification flags to simulate tests.

This checkpoint adds a reusable dispatch fence and strict Online read-back
validator with offline tests. No provider binds to the dispatcher yet.
Central v2 contract, real Desktop/Online writes, ShareFile transfer
scheduler, customer upload quarantine/worker, full sync and licensing
activation remain separate release gates. A failed migration requires
operator-led restore from verified backup; do not blindly downgrade.

# C6/C7 combined customer workspace checkpoint

/connect-client contains company selection, membership-scoped logical flat
folders, paginated explicitly shared approved document list, page-level
accounting status counts, authenticated download, and submission UI.
Administration on /connect-customers creates folders per existing user
membership, allows requested upload permission and places existing document
grants in a folder. Revocation disables membership grants and folders;
no public file URLs or general draft access. Existing unplaced grants use
Shared documents. No automatic sharing or remote ShareFile folder creation.
Folder access is rechecked on download; no caller-provided actor.
Receipts scoped to uploader and folder, never disclose another person's
prior deduplicated original or review status. Actual customer intake is
deliberately denied even if licensing is later connected until isolated
malware scanning/quarantine and intake rate limits exist. The portal itself
is denied by existing central entitlement guard (Connect contract pending).
No live customer access, no production activation, no provider writes.
Offline tests cover pure boundary rules; real Frappe permission, concurrent
revocation, browser and provider testing remain required. Folder hierarchy,
self-service account invitation and full tenant-scoped licence enforcement
remain outstanding. Previous offline CI passed through 1f4394f.

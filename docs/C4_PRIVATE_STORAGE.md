# C4 customer private storage foundation

New customer quota policy on /connect-customers. Operator verification flag
abenext_connect_private_storage_verified must be true before enabling. This
flag is a deployment prerequisite, not a license grant. Do not set it until
filesystem permissions, access paths, backup and restore are tested.

New file-backed drafts use site/private/abenext-connect-originals with
customer/company/draft hex identifiers, 0700 directories and 0600 immutable
files. No public File URL, no symlink traversal, no overwrite; SHA-256 checked
on write/read. Manual intake, ShareFile import, OCR and authorized original
download share the same adapter. Existing inline originals remain unchanged.
Per-customer quota counts all originals associated with bound companies
(including legacy and historical copies); new writes serialized by existing
site lock. Quota is a local upper bound, not billing entitlement. Defaults
suggested in UI are 100 documents / 512 MiB; admin can choose bounded limits.
File size remains 5 MiB and OCR remains 3 pages. Document list returns latest
100 records; pagination beyond this is still needed. New file-backed drafts
cannot be deleted by diagnostic remove endpoint. No auto migration.

Custom storage is outside standard private/files; standard bench file backup
must not be assumed to include it. Operator must add this directory to
consistent database+filesystem backup and restore, verify ownership/modes and
deny HTTP access. DB rollback after file publication can leave an orphan;
retain for operator reconciliation, never silently delete. DB quota excludes
orphans; filesystem reserve is an additional guard, not total disk quota.
No encryption-at-rest beyond deployment storage controls. Existing production
activation, provider write and portal entitlement blockers remain. Frappe,
filesystem permissions/backup and browser integration must be verified on
deployment before operational use. No server changes performed.

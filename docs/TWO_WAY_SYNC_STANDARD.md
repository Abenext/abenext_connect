# Two-way synchronization — owner acceptance requirements

Owner direction: QuickBooks Desktop/Online and ShareFile must support manual
and automatic two-way sync. Connect and ShareFile must each hold actual copies
of uploaded documents, not only links. Commercial licensing integration is
deferred separately; no production entitlement override is introduced.
Only abenext_connect is changed.

## Shared reconciliation

One shared planner compares verified source/target IDs and normalized content
with the last acknowledged equivalent baseline. Identical content is a no-op;
a change on one side is transferred in the permitted direction; divergent
changes or changed identities require review. Missing mapped objects never
trigger automatic deletion or recreation. Unknown remote outcomes require
reconciliation before retry. Deterministic scoped operation fingerprints
are provided; they are not durable deduplication until persisted and claimed
transactionally. Both adapters need provider version preconditions, durable
queue/lease, bounded retries and checkpoints updated only after acknowledged
success. Do not match financial records by names alone or files by filenames
alone. Do not use an incomplete listing as proof of deletion.

## QuickBooks

Configuration UI: per-business verified company mapping, selected master and
supported transaction types, import/export/two-way, manual/automatic, interval,
last successful inbound/outbound sync, pending approvals, conflicts and errors.
Desktop automation uses a running Windows Web Connector and its supported
schedule; server cannot open a local company file itself. Online has separate
OAuth and provider adapter. Start with company identity and read-only import,
then approved Create/Edit on a backup/test copy, confirm ListID/EditSequence
and re-read, then repeat/automatic sync. Customer, Vendor, Account and Item
masters first; transaction types require individual mapping and approval tests.
Reports are read-only; not posted as reports. No automatic financial deletion.
All financial writes require explicit approval policy and durable idempotency;
do not blindly retry Add after timeout. Keep existing independent approval
rules. Live-file test only after test-copy acceptance and explicit scope.
The current Desktop diagnostic is a temporary read-only CompanyQuery, not a
persistent write-enabled Web Connector session.

## ShareFile

Configuration UI: OAuth, verified account and mapped business/client folder IDs,
direction, interval, manual sync, status, retry and conflict review. User
uploads to either side create a private actual copy at the other side. Store
remote item IDs, local file IDs, content hashes, revisions and folder mappings;
compare downloaded bytes/checksum before acknowledgement. Check file and folder
permissions, filename safety, size limits, and quarantine/scan policy.
Use resumable bounded polling or supported change events with reconciliation;
schedule from customer settings. Preserve both revisions on simultaneous edits.
Rename/move only for mapped IDs after path/permission checks. Never propagate
permanent deletes by default. Two-way replicas are not independent backups:
retain separate versioned backups and test restore. Avoid placing every file
in one public folder or exposing long-lived download URLs.

## This checkpoint

Implemented only a pure reusable reconciliation policy and deterministic scoped
operation fingerprints, plus synthetic unit tests. No scheduler, durable queue,
ShareFile OAuth/transfer, QuickBooks master writes, real automatic synchronization,
tenant-level UI or live provider tests in this commit. Tests are added, not
executed. Existing server/site, legacy app and commercial entitlement adapter
remain unchanged. No production release.

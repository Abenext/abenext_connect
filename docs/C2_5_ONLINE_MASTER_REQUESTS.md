# Online master proposals and Desktop service update

Existing /connect-masters review queue supports provider-specific snapshot
links and Online Customer, Vendor, Account and Service Item Add/Modify
proposals. Online IDs/SyncTokens are never interpreted as Desktop identities.
Candidates are JSON-shaped previews, not executable API bodies; numeric
price strings require future exact serialization. Snapshot name collision
checks include both Customer and Vendor, but Employee and live provider
uniqueness remain unchecked. No contact clearing, account-type changes,
hierarchy or inventory writes. Desktop ItemQuery requests pricing mode
aggregates and retains only explicit single SalesOrPurchase price mode.
Old snapshots remain checksum-compatible but cannot approve Service Item
modification without newly captured mode. No change to existing approved
Desktop digest format. Review queue uses the same independent reviewer and
frozen evidence. Live preflight and dispatch still absent, no central
entitlement override. Current code does not implement durable two-way
baseline reconciliation beyond existing pure sync policy; this remains
next work. Real Frappe migration, Intuit API/QBXML compatibility and
browser verification pending. Prior 8eaa41c CI passed. No live writes.

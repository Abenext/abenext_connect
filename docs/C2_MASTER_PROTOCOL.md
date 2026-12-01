# C2 — master-sync protocol checkpoint

Scope: owner-authorized source reuse, no new functionality beyond Connect v1.1.
The uploaded archive SHA-256 matches the pinned baseline
8e163d8a2031045fda2362a1f6d71be7a94b6adf00e5960d2a00457875a52fbd.
Its master2way/core.py matches the pinned before hash
3e27688a207715a3a5e58c86df6ed6829ab3667908ca292eb4ea4fb41f3a3ed9.
This is not proof of the running server revision or of the later patch.

## Implemented
- One internal read-only QBXML module for Customer, Vendor, Account and Service
  Item queries, exact identity lookups and bounded iterators.
- Shared response parsing, request identity validation, explicit envelope checks,
  XML size/DTD restrictions, duplicate identity detection and Service Item pricing.
- Offline synthetic unit tests. No provider calls, schema changes or new hooks.
- Existing classifier remains unchanged.

## Deliberate differences from legacy
Use standard-library ElementTree, reject ambiguous query modes and out-of-range
limits instead of silently clamping; reject unexpected response envelopes/records
and repeated identities. Support only Service Item queries, not all Item types.
No Add/Mod builder, transport, automatic import or posting in this checkpoint.
No licensing bypass; this is internal code, not a whitelisted endpoint.

## Remaining acceptance
Run offline tests and verified QBXML fixtures against the connector version;
reconcile the newer master-sync patch (including all Item types) and read-only
live schema/hash inventory. Design independent Connect schema, verified company
binding, entitlement/role checks, transactional idempotency and reconciliation.
Full Frappe v15/v16 tests and coexistence tests remain outstanding.
No release or customer deployment until acceptance. Do not modify the legacy app.

# Connect licensing API v2 (staged review branch)

Pinned source: Abenext/abenext-platform @ 1b410ca8bdb40be78e38c7e80c684715acc229e9. Server PR #5 merged, not deployed. Registry PR: https://github.com/Abenext/abenext-platform/pull/1. No activation attempted. Official reference, schemas and fixtures unchanged. Run `python tests/contract_v2/verify_fixtures.py` and application tests in an isolated checkout. Fixture execution pending. Test keys never trusted by application. Do not merge/deploy until all business writes, jobs, external operations, guest callbacks and read-only paths pass integration testing. Existing deny-only entitlement adapter remains until cutover verified. AI task endpoint is not in server PR #5.

## Current implementation and tests

- Activation page and encrypted installation storage, signed refresh, offline evaluation and anti-rollback checks.
- Central grant reservation with same-ID renewal before dispatch, durable Started fence, same-outcome settlement retry and held unknown reconciliation. No local usage counters or signing private key.
- Staged request allowlist, Connect-only document event guard, OCR worker entry guard and read-only portal viewing with existing membership ACL. Unmapped methods intentionally fail closed. This is **not** the complete read-only compatibility audit; existing deny-only adapter is retained for unported callers and must be removed at cutover.
- Meta/Twilio submission calls have the central usage fence; the send RPC remains denied until preflight/readback/callback and the other external paths are ported. Existing provider consent and journal rules retained.
- Local cryptographic check of official fixture payloads from the pinned source: 4 Ed25519 signatures verified (active, grace, read-only and grant); tampered grant rejected; 3 HMAC requests reproduced (8 checks passed). The official full schema/reference script and Frappe suite are not yet executed. Local git checkout could not resolve github.com; the GitHub connector could read and commit sources but not execute a remote checkout.

### Remaining release gates

1. Audit every whitelisted method and direct mutation (including alternate RPC/REST routes), every background worker/scheduler and provider callback. Complete the allowlist and use one central guard throughout; remove the old deny adapter only after coverage. Restore full authorized local read/report/export compatibility.
2. Port all external operations (QuickBooks Desktop/Online, ShareFile, provider reads, email intake, webhook receive, media, Engage handoff), including OAuth/diagnostic paths and in-flight reconciliation. Reserve immediately before each actual operation; no test-window bypass. No live commercial send is enabled by this branch.
3. Verify the full signed fixture suite and actual Connect Frappe integration tests for active/read-only, expired renewal, revocation, unknown and settlement recovery. Inspect server scope binding and plan/registry enforcement before production.
4. Merge approved registry entries and have Server operator load them. Deploy only when separately approved. AI task remains blocked until v2 task endpoint and schema validation exist.

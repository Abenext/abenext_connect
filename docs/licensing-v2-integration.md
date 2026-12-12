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

## Registry approval and manual Online capture (12 December)

Registry main at 3e87e73e95aadac7914a24cb13b40dd1e5bce1c7 now contains 12 approved Connect feature IDs (C01–C11 plus explicit WhatsApp send). PR #1 was closed without merge because central approval incorporated the entries separately. The exact approved registry is vendored. Grant actions exclude local read/write, voice call and proposed FAQ AI. Manual Online capture now reserves one stable sync grant for each page, including any necessary token refresh in that logical operation; an already-started page cannot replay. Existing authorized company scope remains mandatory. OAuth authorization/exchange, Desktop, scheduled provider reads, ShareFile and other external operations remain unported and blocked by the staged RPC guard. More audited local reads, exports and configuration actions are registered. Full Frappe integration and official fixture execution remain pending; no production requests made.

## Desktop read-only connector grant integration

The shared Desktop SOAP reader now fences every outbound fixed QBXML query (company verification, master preview, full master snapshot, transaction/master preflight and bank comparison) with a central unmetered finance sync reservation and durable Started record. Manual, scheduled and persistent registration paths require current company scope and central entitlement; scheduled tests additionally require automation. Successful authenticated responses settle used with zero units; unmatched/failed/closed requests are held for reconciliation. Duplicate send requests cannot replay the query. The static certificate check and authenticated close/settle protocol remain available on expiry. The separate Desktop write-test/posting routes remain blocked. Company mapping must already exist; no configuration is silently bound. Source regression tests added; actual QBWC and Frappe runtime tests pending. Do not deploy this review branch.

# Consolidated C2.5–C8 release gate

This checkpoint is not a production activation. All phases must be verified
against the approved master scope. Do not set operator flags to simulate
success, bypass entitlements, or deploy from an unreviewed branch.

- C2.5: Desktop and Online master proposals, read captures, name mirror and
  read-only preflight; scoped Desktop gate. Actual writes and full-field
  two-way sync are still absent. Online transaction candidates now recheck
  independent assignment, environment and realm. Online master preflight
  is a separate remaining implementation; do not claim completion.
- C2.6: company evidence includes master proposals, mappings, ShareFile
  plans, scheduled runs and infrastructure flag state. Flags are not health
  tests; no provider credential details returned.
- C3: revalidate independent reviewer on Desktop duplicate check and
  transaction preview and Online export. No financial posting or live bank
  register reconciliation. Approval assignment cannot change with pending
  master requests.
- C4: scan both OCR modes using the isolated scanner; verify exact bytes
  when deduplicating. This does not establish a quarantine service, and
  original downloads remain subject to existing access rules.
- C5: upload plans reserve stable filename-scoped pending operation journal
  after read-only checks. No remote upload, acknowledgement or automatic
  transfer. Reverify previously imported original bytes.
- C6/C7: authenticated customer receives explicit blocked readiness
  message; scope check on membership endpoints; no access widening.
  Existing customer ownership, grants and private storage retained.
  Customer secure uploads remain blocked.
- C8: scoped entitlement interface denies every grant. Master platform
  docs/contracts/licensing-api-v1.md remains AI-only. Do not add invented
  endpoint or credentials. Approved tenant authorization/metering and AI
  extraction contract required from Abenext Server.

Required before release: verify offline CI on this exact commit; actual
Frappe migration and browser/permissions tests on isolated environment;
test customer Abenext, explicit company ownership, private storage backup
and restore, scanner, real OAuth and QBWC read validation. Implement and
verify write transport/acknowledgement/unknown-outcome recovery, ShareFile
file transfer scheduler, quarantine/rate limits, central licensing and
client activation. No live server or main branch change in this batch.

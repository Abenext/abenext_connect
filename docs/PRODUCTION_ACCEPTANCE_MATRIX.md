# Connect acceptance matrix — not a production release
All gates require operator evidence; no configuration flags have been set.
No installation or external provider operation has been performed.
 
| Workstream | Code available | Required acceptance / remaining work |
|---|---|---|
| QuickBooks | Online sandbox service Invoice/Bill create, exact readback, operation journal and remote ID; Desktop read-only capture | Isolated test realm, verified approval and live master/account/tax defaults, duplicate/no-retry proof, DB recovery and lock duration; Desktop authorized write lifecycle and master/transaction update reconciliation still not implemented |
| ShareFile | Read-only import/scheduler, explicit test-folder create-only upload and byte readback | Exact allowlisted test scope, provider standard upload response and readback, unknown outcome and concurrent same-name tests; automatic outbound scheduling and update/version conflict handling still pending |
| WhatsApp | Meta/Twilio signed incoming, screened media queue including direct Twilio media API; Twilio internal send/readback | Twilio SDK, API key, authenticated callback and real media test; signed timestamp/recipient verification, durable consent/revocation and opt-out, provider message status journal, Meta send and other provider adapters; no live send yet |
| Engage | Local consent handoff | Engage maintainer must publish scoped authenticated request/status contract; no direct use of isolated test calls or raw logs |
| Central Server | All eleven scoped feature gates deny by default; readiness dashboard | Maintainer-approved contract and implementation, per-operation grant and usage reservation/settlement, revocation, identity binding, versioned fixtures, backward-compatible AI v1 |
| Installation | Existing standalone Frappe package and migrations | Operator must approve target staging site, backup/restore, exact commit, install/migrate/build/restart, runtime and browser validation; no pull until authorized |

## Test sequence
1. Check exact committed SHA, offline CI, migration and isolated test site,
   verify no live provider credentials or customer data in fixtures.
2. Verify admin/reviewer/portal permission and denial across customers.
3. Verify scoped credentials and read-only provider diagnostics first.
4. Execute one independently approved sandbox invoice/bill or designated
   ShareFile test-folder upload only after central authorization. Inspect
   journal and verified remote identity. Never retry an ambiguous outcome.
5. Test signed WhatsApp callbacks, media screening, opt-out and outbox
   acceptance versus delivery; actual sending requires remaining gates.
6. Test Engage handoff and central quota/revocation only after approved
   cross-product contracts exist. No fictitious endpoint or local grant.
7. Record actual evidence, fix defects, rerun CI/runtime acceptance, obtain
   operator sign-off before deployment to any production site.

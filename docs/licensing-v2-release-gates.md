# Connect v2 release acceptance — review branch

## Implemented in Connect
Approved registry, signed activation/refresh/offline state, single guard, local read-only routes, durable operation IDs, usage grants, grant renewal only before dispatch, settlement and provider adapters. Offline CI includes the official fixture verifier and application tests. The central server owns licensing, usage and reconciliation; no new local billing system.

## Must be verified before merging or deploying
- Central server: the current develop api_v2.py _grant checks registered product actions and compute_state, but does not visibly compare the supplied scope_digest to an authorized installation scope list or check per-plan feature membership before issuance. Confirm/fix with Server owner against contract section 7; no client bypass or replacement server.
- On a disposable Frappe v15 site, exercise activation with a non-production code issued by a deployed staging v2 server. Verify active/grace/read-only transitions, request aliases, document hooks, ACL, scheduler/worker pauses and existing authorized downloads. Do not use abenext.com production activation.
- Use dedicated provider sandbox accounts, verify exact scope and consent, grant expiry immediately before operation, accepted/rejected results, dropped response, process restart, no duplicate external write, and settlement retry after expiry.
- Signed opt-out and in-flight delivery reconciliation on expiry require provider-side acceptance. Do not enable live send until verified.
- Central AI task endpoint is not available in the reviewed server; leave external AI disabled. Do not route to v1.
- Review the registry approval, central scope policy, production configuration and staging results before release. Production main remains unchanged.

No live test or deployment was performed by this change. Offline test doubles exercise the actual client journal but do not substitute for Frappe/provider acceptance.

## Staging execution

Central maintainer handoff: [Server issue #1, comment 7660539342](https://github.com/Abenext/abenext_server/issues/1#issuecomment-7660539342). No duplicate issue created. Existing disposable Bench fresh-install adapter now requires the v2 metadata/column, private DocType, Password field, installation UUID, actual hook registration, default read-only, no existing usage, local read and posting denial checks. Run the read-only check on a provisioned disposable `connect-test-*.local` site after install:

```bash
bench --site connect-test-smoke.local execute abenext_connect.licensing_v2.staging.report
```

This checks the real site without activation or any provider request. The fixed production licensing URL must not be used to activate a staging installation until the central owner publishes an approved staging activation arrangement; do not override the endpoint or ship test keys. No disposable Bench access or staging central endpoint was established in this development session. Actual staging execution remains pending.

## Final recovery and transport checks

Local crash recovery now waits until 24 hours after the recorded signed grant expiry, not dispatch start. Exact repeated terminal settlements return the previously confirmed outcome; conflicting outcomes remain refused. No provider re-dispatch is performed. HTTPS uses an isolated Requests session with certificate verification, no environment proxy/netrc overrides, no redirects, bounded response size and a response-stream deadline. This may require network administrators to provide direct verified HTTPS egress. Server develop scope/plan enforcement and staging execution are still outstanding as of this review.

## Central authorization implementation handover

Server draft [PR #12](https://github.com/Abenext/abenext_server/pull/12) proposes the Connect-only scope and plan feature enforcement, fail-closed for unconfigured installations. Server owner must approve provisioning policy and verify migrations/acceptance before deployment. In Connect, an administrator can retrieve an exact company scope digest from the read-only RPC `abenext_connect.licensing_v2.api.scope_provisioning` with the existing company_scope identifier. The reply contains product, site domain, installation UUID and digest only; it does not register any scope or grant rights. Provide this to the central administrator for independent ownership verification. Do not configure production scopes or issue an activation code before approval.

## CI-hosted isolated Frappe smoke

The separate staging-smoke workflow creates a disposable Frappe v15 Bench on a GitHub Actions runner with temporary MariaDB and Redis services, installs the exact review source, and executes the non-activating report. A passing run proves only fresh installed-site smoke checks, not licensed provider acceptance. No central secrets, real customer records or production endpoint activation are used. The job must pass before this evidence is claimed.

## Review hardening

Central reservation is requested before the business dispatch fence for Meta, Twilio, 360dialog and QuickBooks Online postings. A denied reservation cannot advance a pending business journal to Dispatched. For messaging, local consent/authorization is rechecked and the signed started grant is verified immediately before the first transfer; a known pre-transfer refusal settles unused. Settlement verifies the original installation before changing local state. No provider retry is introduced. Central owner approval, approved licensed staging and AI contract approval still required; these fixes are not production activation.

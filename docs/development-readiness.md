# Abenext Connect — development readiness

## Evidence and release gate

Reviewed base revision: `79bb99e3088f3c368c257ff6da993a4b5f09cdd6`. This is a private development application, not a commercial release. Central licensing remains intentionally deny-only. Do not interpret local configuration flags, static checks or saved records as provider verification.

At review time, 13 workspace templates, 17 directly referenced JavaScript files and six referenced stylesheets were retrieved. All 17 JavaScript files parsed. Administrator workspace context controllers were inspected; master and approval routes intentionally also support signed-in users subject to endpoint permissions. The client route is signed-in only at template level and requires member-scoped entitlement at the API. This is not an exhaustive endpoint permission audit. No server migration, Python test suite, live browser or provider integration was executed during this review.

## Module validation matrix

| Module | Required staging validation (not passed yet) |
| --- | --- |
| C01 Finance Sync | Desktop QBWC window expiry, Online OAuth isolation, scoped master and transaction read/write reconciliation, duplicate and unknown outcome |
| C02 Documents | Private upload/read/download, approval permissions, recycled documents, revision fences, storage quota |
| C03 OCR | Isolated scanner, OCR worker limits, malformed files, duplicate invoice and approval workflow |
| C04 Files & ShareFile | OAuth, authorized folder mapping, selected import/export, conflict and version reconciliation |
| C05 WhatsApp | Verified webhook signatures, channel isolation, documented consent, delivery state and approved sends |
| C06 Email | Dedicated account ownership, scoped received mail, approved outgoing workflow |
| C07 Inbox | Cross-tenant denial, attachment screening, local bot and message history |
| C08 Calls | Engage contract, consent and completed-call scope; no live call assumption |
| C09 Portal | Member and folder revocation, current revision, batch upload, duplicate results, requests, exports, branding |
| C10 Automation | Default disabled, scheduler locks, journal, failure recovery and no duplicate operations |
| C11 Control Center | Administrator access, customer/company ownership, deletion guard, onboarding and readiness evidence |

## Repeatable staging acceptance

1. Take and verify database and private/public file backups. Use a disposable staging site or restored copy; do not test real customer data or real provider writes without approval.
2. Record exact pre-upgrade commit and installed apps. Confirm Python/Node/Frappe compatibility and available disk space. Run the static checker and offline suite from the committed checkout.
3. On a clean staging site, install the app with its supported Frappe dependency; on a restored staging site, run site migration and asset build. Verify new Portal Request, Portal Audit, customer branding and folder category metadata. Run migration again to check idempotence. Never remove or bypass licensing guards.
4. Test Administrator, Guest, signed-in non-member, member A and member B against the module matrix. Test direct API requests as well as UI; verify no unauthorized records, raw files or cross-company results. Include invalid CSRF, wrong HTTP method, invalid identifiers and stale configuration revisions.
5. Verify desktop and mobile at 360, 768 and 1280 CSS pixels: navigation, focus, table overflow, action menus, dialogs, progress, list settings and empty/error states. Confirm all static assets resolve. Test denied portal state with actual current entitlement.
6. When approved infrastructure and contracts exist, use isolated provider test accounts for the matrix. Record actual result, timestamp, exact commit and evidence per case. Do not claim a send/post from a draft or queued state.
7. Rehearse backup restore and recovery. Release packaging, checksum, install journal and rollback verification remain required. Do not publish a customer release until all gates pass.

## Commands (after an authorized checkout on staging)

```sh
python tools/check_release.py
python -m unittest discover -s tests -q
# On staging bench only, after backup verification:
bench --site STAGING_SITE migrate
bench build --app abenext_connect
bench --site STAGING_SITE clear-cache
```

Production-ready: **No**. Missing central contract, provider/runtime evidence, full permission verification, migration/restore and release acceptance remain blockers.

## Combined C01–C11 regression and control center

`python -m unittest discover -s tests -p test_module_acceptance.py -v` runs one offline boundary group per catalog module. The customer company readiness table displays schema presence, scoped saved record counts, entitlement and unverified runtime state for all 11 modules. Historical sync runs are explicitly labeled, not current successful operations. The report performs no provider calls and cannot activate any feature. Offline results still require execution and staging evidence before any production release.

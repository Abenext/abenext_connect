# B2B self-service configuration acceptance standard

Owner direction, 2026-12-01: customer-facing configuration is self-service,
with onboarding starting at the live Abenext website. All implementation for
Connect belongs to the new abenext_connect app. Do not modify the legacy app.

This is an acceptance requirement for the approved Connect v1.1 capabilities,
not authorization to add unrelated features or change sibling repositories.
Reference: pinned platform master b4ae956e2ff946ca5a145ce2be4edde2efa1bcb8,
commercial onboarding plan, master product architecture section 3, licensing
API v1 compatibility rules.

## Customer journey

Website account and email verification -> product/plan selection -> authorized
installation activation -> business setup -> module configuration -> connection
test -> mapping/preview -> team access -> first successful job -> dashboard.
The Connect-side setup wizard must expose completion state, understandable
validation messages, resume and retry. Customer provisioning topology and
commercial terms are platform decisions; do not assume shared-site tenancy or
automate creating production sites without an approved provisioning contract.
For self-hosted installations, initial infrastructure installation may remain
an administrator responsibility. Routine business setup requires no SSH, SQL,
bench console, source edit or manual database modification.

## Configuration and security

- Customer-specific URLs, business/company identifiers, QuickBooks mappings,
  provider connections, accounts, routing, schedules and templates are validated
  records, not source constants. No customer-specific defaults.
- Non-sensitive business settings are editable by authorized business admins in
  the custom frontend. User permissions govern every server-side operation.
  Secrets are write-only/masked in UI, encrypted at rest, never returned in APIs,
  logs, browser storage or client-side bundles. Support rotate and disconnect.
- Technical protocol constants, validation constraints, immutable feature IDs,
  platform security policy and trusted service discovery are not tenant-editable
  settings. License and plan entitlements are authoritative from Abenext Server;
  local toggles can only narrow them. No production bypass or guessed contract.
- Derive business context and permissions from authenticated session, server-side
  mappings and verified provider identity. Validate every operation, webhook,
  record lookup and background job within that context; cross-business access
  must be denied. Treat credentials and endpoint inputs as untrusted; enforce
  HTTPS and provider allowlists/SSRF protections where applicable.
- Every integration has a setup screen, connection status, Test Connection,
  mapping preview, safe error details, sync status and audit trail. No external
  side effect merely from saving a setting. Explicit activation and validated
  permissions required. Read-only test/preflight before financial writes.
- Reuse one frontend settings pattern, one shared validation path per field
  type, and provider adapters behind capability-specific services. No duplicate
  scheduler, API, DocType or active provider engine. Persist safe defaults and
  allow authorized changes without code edits.

## C2 Finance first-run acceptance

Choose Desktop or Online, follow provider-specific authorization instructions,
identify the company using verified provider data, map it to the selected
business, choose allowed master types and sync policy, preview existing
Customer/Vendor/Account/Item records, configure income accounts and approval
roles, test read-only connection, then activate only entitled and tested
operations. Desktop requires the customer's QuickBooks Web Connector setup;
Online requires provider OAuth consent. The app must guide both without
pretending desktop software or third-party accounts can be provisioned silently.
Financial posting disabled by default; independent approval and durable
idempotency required before enabling. Current master planning code is offline
only; it does not authenticate a company or implement live synchronization.

## Release gates

Fresh supported Frappe install, no legacy/ERPNext dependency, coexistence,
desktop/mobile keyboard-accessible UI, onboarding resume, configuration
validation, permissions, tenant isolation, secret redaction, entitlement and
failure-path tests. Acceptance requires running tests; adding tests is not
evidence of passing. No customer release before verification and owner approval.

## Cross-product blockers

Website signup/checkout/provisioning and generalized Server licensing are not
implemented by the current Connect branch. The pinned commercial onboarding
plan describes them as proposals; existing licensing API v1 is AI-specific.
Connect consumes approved contracts when published, fails closed for unavailable
entitlements, and does not implement competing billing, licensing or identity
systems. No changes to abenext_website, abenext_server or production sites in
this checkpoint.

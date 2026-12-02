# C4 local accounting mapping and AI readiness

Source: master platform docs/architecture/ABENEXT_MASTER_PRODUCT_ARCHITECTURE.md
requires all model calls through Abenext Server; no customer-specific provider
keys in Connect. docs/contracts/licensing-api-v1.md only defines ping, ai.ping,
bank.suggest, watchdog and collections tasks for installed AI clients.
No Connect extraction/mapping task or tenant-scoped entitlement/meter
contract is published. No external request, credential or fabricated endpoint
added. Central AI connection readiness in the document review shows blockers.

Local mapping assistant uses explicitly selected verified-integrity same-company
snapshot and saved review revision. Exact active name/ID candidates only; no
fuzzy auto assignment, no inactive or cross-company identities. Duplicate
names reported as ambiguous. Service item restriction noted. Bank/card
account suggestions require an entered account, never guess expense category
from merchant, description or tender. Display ID/name candidates; manual
selection, saved review and independent approval remain required. No provider
write or AI call. Local mapping is deterministic, not AI inference. Offline
tests added, real Frappe/browser and provider checks still pending.
Previous scheduler CI passed; OCR/extraction CI needs separate verification.
No production changes.

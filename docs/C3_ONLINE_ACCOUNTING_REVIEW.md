# Online accounting review and blocked posting candidates

Online master lookup and independent approval use exact active Online IDs
and SyncTokens from a current scoped Online snapshot. Validation evidence
contains Online snapshot identifier, checksum, realm and environment;
Desktop Link field remains empty. Existing Desktop frozen approvals are
unchanged. Non-invoice Online documents remain document/statement review
without master snapshot; Online register matching is not implemented.

Simple untaxed service invoices/bills only. Construct JSON-shaped candidate
using decimal strings (not dispatch-ready wire JSON). Fixed read-only
DocNumber query before preparing, any possible duplicate blocks. No-match
is not a uniqueness guarantee. Persist blocked plan and stable operation
journal reservation scoped to customer, realm/environment, kind and
document number. A different plan for same number blocks. No claim,
dispatch, posting, retries or automatic sync. Live tax defaults, home
currency, item/account mappings, actual request serialization, read-back
and central entitlement remain prerequisites. Previous QBO CI passed;
new offline and runtime integration tests pending. No live changes.

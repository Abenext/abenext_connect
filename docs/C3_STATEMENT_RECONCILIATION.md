# Bank and credit card statement reconciliation checkpoint

Saved statement arithmetic checks opening/closing balance, dates, movement
direction, currency and bank running balances. For credit cards the expected
convention is liability owed (charges increase, payments decrease); for bank
accounts deposits increase and withdrawals decrease. Chronological rows and
ISO dates required. Approval of new bank/card statements requires balanced
arithmetic, but is not provider reconciliation.

Administrator selects same-revision master snapshot and exact active Bank/
CreditCard account ListID, confirms a user-supplied normalized register CSV.
Exact header TxnID,AccountListID,Date,Currency,Reference,Amount. Signed amount
uses the same convention as statement. Unique transaction IDs and account/
currency validation. Compare date, signed amount and reference; show candidates,
ambiguities, competing matches and missing candidates. No automatic acceptance
or posting. Persist comparison evidence and checksum, draft revision, snapshot,
account and actor. CSV is not authenticated QuickBooks data and not stored in
raw form. No actual QuickBooks register export/import adapter, full accounting
reconciliation, transaction creation, clearing or financial writes. Maximum
200 statement rows / 2000 register rows / 512 KiB CSV. Real Frappe/browser
test pending. Existing approvals unchanged; no legacy/live server changes.

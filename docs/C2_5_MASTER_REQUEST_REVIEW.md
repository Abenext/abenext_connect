# Desktop master requests

Administrator /connect-masters submits immutable Add/Modify proposals for
Customer, Vendor and Account, plus Service Item Add. Current customer-owned
Desktop registration and same-revision, checksum-verified company-file
snapshot required. Existing active exact ListID/EditSequence used for
Modify. Reject matching snapshot names and duplicate active proposal for
target. Service Add requires active Income/OtherIncome account. Item Modify
deferred because existing snapshot does not contain verified pricing mode.
No hierarchy, account type change, inventory, deletion or automatic linking.
Assigned independent reviewer uses same page and can approve blocked or
reject with note; requester cannot approve. No live preflight, QBXML
dispatch, Online master write, operation executor or two-way sync yet.
Current approval is a local review record, not write permission. Provider
name uniqueness across master types, live identity changes and actual
Frappe permissions must be validated before dispatch. Offline lifecycle
tests updated to stub newly introduced registration adapter alongside old
schedule; previous CI failed three tests due missing Frappe in fake harness.
No server changes.

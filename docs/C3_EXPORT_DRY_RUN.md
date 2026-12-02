# Desktop transaction export dry run

Simple untaxed Service Item InvoiceAdd/BillAdd candidates, built from immutable
independently approved review. Current Desktop configuration and original draft
revision required. Latest same-review reference check must report no match in
the last 15 minutes. Exact decimal line and total validation, deterministic
request checksum and one preview per check. Private stored candidate; no public
XML export, network dispatch, posting state or entitlement override. Candidate
may still be rejected or produce different accounting effects in QuickBooks:
actual tax/account defaults, home currency, live masters, provider schema and
authorization are not verified. Read-only no-match does not guarantee uniqueness.
The offline acknowledgement parser is conservative and never a retry instruction.
Frontend shows blocked preview and history. Actual dispatch intentionally absent
until separate write authorization, licensing, durable dispatch/reconciliation
and test-company validation are in place. No live server or old app changes.
Reference: https://developer.intuit.com/app/developer/qbdesktop/docs/api-reference/qbdesktop/invoiceadd
and https://developer.intuit.com/app/developer/qbdesktop/docs/api-reference/qbdesktop/billadd .
Full provider reference content not accessible in the retrieved HTML; verify
against installed SDK before any dispatch.

# Consolidated C2.5–C6 checkpoint

Owner requested all six milestones before deployment. The previous exact branch
commit 3f25c8f861835dc27b0d00802cad22b35a212d69 passed GitHub offline CI. This
checkpoint adds an internal Frappe database-backed operation journal (unique
name, row locking, leases and revision checks), review-only single-currency
invoice/bill arithmetic and independent approval policy, readable-text
classification/candidate extraction, and private file content/filename
integrity helpers. No provider dispatch or external AI call, no public client
file endpoint. Existing entitlement adapter remains deny-only.

C2.5: diagnostic + partial master protocol; durable journal added, actual
worker/transport integration, all-item writes and persistent master sync pending.
C2.6: see shared UI checkpoint.
C3: internal transaction review policy, no persistent review queue/transaction posting.
C4: readable-text review, OCR engine and document persistence/workers pending.
C5: file integrity + shared journal, no ShareFile OAuth or upload/download.
C6: no customer portal ACL/data access/replication implemented yet.

The operation store is internal and requires actual Frappe transaction tests
before use; no scheduler is registered. Never claim success before provider
acknowledgement. Do not deploy as a completed release. No production site or
legacy app modifications. Licensing deferred separately.

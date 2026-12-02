# Private accounting document draft checkpoint

New Administrator-only document workspace with company configuration selection,
5 MiB PDF/PNG/JPEG upload, SHA-256 deduplication scoped to configuration revision,
private database test copy (no public File URL), authenticated original download,
sandboxed PDF/browser image preview, editable schema-specific rows, persistent
draft revision and ready-for-review flag. 20 originals total per site; explicit
test-draft removal. No automatic deletion of external originals. Original byte
signature validation is not malware scanning: trusted authorized test documents
only. Private DB storage is a bounded diagnostic design, not production DMS or
customer portal storage; backups may retain deleted originals. Real Frappe and
browser testing required. OCR utility remains separate; paste extracted text
to reuse classifier/candidate logic. No automated OCR worker, table extraction,
independent approval, transaction dispatch, ShareFile OAuth or ACL portal yet.
No entitlement bypass, production deployment or legacy modifications.

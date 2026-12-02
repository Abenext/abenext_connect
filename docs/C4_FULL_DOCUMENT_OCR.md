# Full-document OCR and screening checkpoint

Administrator document review can select preview (3 pages) or screened full
mode (maximum 12 PDF pages, 5 MiB, 28,000 extracted characters, 600-second
processing budget). Full mode runs isolated ClamAV before parsing, checks
PDF page count and encryption with pdfinfo, extracts each page separately
and OCRs pages with insufficient embedded text. Records page count, method
and readability; never silently truncate oversized text or page count.
Suggestions only, no automatic approval, accounting posting or external AI.

Requires existing verified OCR worker flag and separate operator flag
abenext_connect_full_ocr_verified=true ONLY after actual isolated worker
tests. ClamAV with updated daily definitions in /var/lib/clamav, Poppler,
Tesseract, bubblewrap and prlimit required. File mtime freshness guard is
not a signature-age guarantee; operator must verify update mechanism.
No positive malware-free guarantee: clean means no threat reported.
Scanner nonzero or unavailable fails closed; rejected originals already
in private storage are not deleted. This is screening before full OCR,
not a quarantine/intake service or a guarantee that existing preview or
download paths are safe. Public portal uploads remain blocked. Full mode
retains existing 200 row suggestion limit; skipped candidates need review.
Non-English language, complex layout, low-quality scans and unsupported
formats require manual review. No new live server changes. Offline tests
use fake runners; real scanner, namespace, timeout and browser tests pending.

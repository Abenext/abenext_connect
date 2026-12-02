# C4 isolated OCR preview worker

Administrator can request explicit trusted-original OCR on the long queue; one
current job per site, revision and token fences, 15-minute expiry, no automatic
approval. Structured header and row suggestions persist; raw OCR text is not
saved. PDF text first, image OCR fallback, up to 3 PDF pages. Conservative
statement/invoice row candidates require explicit headers, exact ISO dates and
unambiguous amounts; incomplete/ambiguous rows skipped and counted. No
guarantee of complete extraction or balance reconciliation.

Infrastructure: non-root Linux worker, bubblewrap (unprivileged namespaces),
prlimit, Poppler, Tesseract and language packs. Sandbox has no network,
read-only system runtime, private temporary working directory, bounded CPU,
memory, output and timeout. Fail closed, no fallback. Do not enable until
operator verifies sandbox, resource bounds, file trust, worker identity and
permissions on the actual deployment. Site config boolean
abenext_connect_ocr_worker_enabled defaults false; infrastructure-only gate,
not licensing. No server packages or site configuration changed. CI tests
policy/parser, not actual sandbox or Frappe queue. Production DMS, all pages,
arbitrary bank layouts, customer ACLs and financial posting remain pending.

Frontend now includes OCR request, status refresh and explicit Apply Suggestions.
Snapshot master lookup requires a user-selected snapshot matching the draft's
company and configuration revision. Only known active Customer/Vendor/Account/
Item names are displayed (maximum 25); no automatic assignment or live validation.

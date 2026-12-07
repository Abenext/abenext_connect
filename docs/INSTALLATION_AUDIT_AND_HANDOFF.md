# Installation audit and cross-product review
Source audit checks local DocType link targets, schema/controller consistency,
templates/assets and required files in the built wheel. New CI job builds
a wheel and checks its actual contents. No production release or ZIP installer
was generated or installed. Python/Node offline tests cannot establish Frappe
permission, migration, scanner, real provider or browser behavior.

Cross-product review requests:
- Engage C08 request/status contract: https://github.com/Abenext/abenext_engage/issues/1
- Server scoped license/usage and AI task: https://github.com/Abenext/abenext_server/issues/1
No approved contract or live cross-product implementation currently exists.
No changes to Engage/Server production code.

## Isolated staging only, after operator explicitly authorizes deployment
Before pull: record local branch, SHA, git status, site and app versions.
Back up DB and public/private files and verify restore. Confirm clean branch
and exact CI-passed commit. Do not force reset. Ensure site is an isolated
test site; shared bench restart affects other sites.
After approved pull/migrate/build/cache clear/restart:
    bench --site TEST_SITE execute abenext_connect.install_preflight.report
Check no missing DocTypes/metadata, inspect actual database schema, verify
optional runtime modules (requests, PyJWT, Twilio SDK, Werkzeug) and Frappe
v15 compatibility. Do not install or upgrade shared dependencies blindly.
Verification flags should remain unset unless actual tests passed; report
lists names only, no credentials. Run authenticated route/role/tenant tests,
scanner/storage tests and isolated provider tests in production acceptance
matrix. No external call, send, accounting post or file write without
approved scoped grants and exact test authorizations. Do not simulate
licensing with local flags.

Remaining: Gupshup ingress, Infobip service timestamp, Vonage/Sinch live
dispatch/status proof, provider runtime tests, Server/Engage maintainer
approval and implementation, complete staging migration and live acceptance.


## Screened Excel and CSV extraction

The document-review worker accepts PDF, JPG/JPEG, PNG, XLSX, XLS and UTF-8 CSV.
Excel readers run in the same network-isolated bubblewrap/prlimit boundary as
OCR, using the distribution's `/usr/bin/python3`. On Debian/Ubuntu install
`python3-openpyxl python3-xlrd python3-defusedxml` using the system package
manager and verify imports with `/usr/bin/python3 -I`. Do not install a parser
into an unmounted bench environment and assume the isolated reader can use it.

The existing 5 MiB file, 12 PDF page/worksheet and 200 accounting candidate row
limits remain. Worksheets also have explicit bounds of 2,000 rows, 40 columns,
40,000 total cells and 120,000 extracted characters per workbook. Encrypted,
active-content, unsafe, malformed and over-limit inputs fail closed. XLSX
formulas are not executed; cached values are only suggestions. Legacy XLS and
missing formula caches require manual review. Each readable sheet is classified
independently, never merged into another sheet's accounting totals. For multiple
accounting documents, upload separate sheets as separate originals. Verify
actual bank, invoice and credit-card layouts against the original before
approval. No automatic provider posting.

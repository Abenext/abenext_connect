# Advanced extraction checkpoint

Existing 24 review schemas retained. New explicit POS/merchant report
classification, tender-row suggestions for Daily Sales/POS/Merchant
Settlement, Utility Bill line extraction, explicit institution and last
four digits, and operator-selected document type for pasted extracted text.
Invoice seller/buyer direction remains unverified unless selected by the
operator. Existing bank/card and invoice row parsing remain conservative.

Daily/POS/Merchant review requires explicit report date, currency, all
header totals including zero discounts and same-date tender rows with
explicit gross/tax/refund/net. Compare each reported total to row sums
independently; mismatches block approval. This deliberately does not assume
a net-sales formula, discounts allocation, tax inclusion, fees or bank
settlement. Multi-day reports and ambiguous/negative/missing amounts
require manual normalization; unsupported layouts are not guaranteed to
extract. No posting, payment creation or financial writes. Existing 200-row
and 28k-character bounds remain. Actual customer statements and POS
formats need verified samples before claiming accuracy. Offline tests
added; latest scheduler and OCR CI not yet returned by GitHub. No live
server change.

# C2.5 — scheduled read-only test

One database-backed registration per site, Administrator explicit confirmation,
24-hour expiry, high-entropy credential hash (no stored plaintext), rotate by
re-generating, revoke by Disable schedule. Save Desktop configuration with 15,
30 or 60 minutes frequency. QWC Scheduler per Intuit QBWC Programmer's Guide,
chapter 4 (https://static.developer.intuit.com/resources/QBWC_proguide.pdf).
Manual test first; enable Windows Auto-Run after successful read. Server
enforces minimum interval and rejects expired, changed or revoked config.
Reuses existing SOAP endpoint and snapshot reader. Each complete run saves
private immutable snapshot and change counts automatically. No writes to
QuickBooks, no permanent commercial sync, no multiple simultaneous companies,
no licensing override. 2000-record/100-page cap. Real Frappe/Redis/Windows
testing and retention/purge policy pending. Old app and live site unchanged.
Disable schedule separately from ending an individual manual test.

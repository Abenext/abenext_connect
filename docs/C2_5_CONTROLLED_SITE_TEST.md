# C2.5 — controlled site diagnostic (owner-directed)

The owner selected the live Abenext site for integration testing. This checkpoint supersedes the isolated-developer-mode restriction for the narrow read-only diagnostic only. Do not turn on Frappe developer mode or alter entitlements. No production sync feature activation.

Administrator explicitly confirms authorized read-only scope and current company backup, then opens a site-scoped 15-minute test window. One window at a time, replacement revokes old credentials, explicit End test window revokes credentials and ticket, expiry fails closed. The SOAP endpoint rejects requests outside an active window. Site Redis locking serializes window changes and authenticated callbacks. QWC URL comes from configured canonical HTTPS host_name or DNS site name, never request Host. Temporary password is single use; no persistent financial writes. Company path and name are verified before one bounded page per selected master kind. Item preview covers Service only.

## Deployment gate

CI must pass at the exact checkout. Verify site backup and schema/route collision checks, deploy only to an owner-authorized site with HTTPS, restricted Administrator access and rate-limited inbound web traffic. Reload only the Connect configuration DocType if already installed; no unrelated migrations. Restarting shared web/worker processes affects all sites. Open /connect-quickbooks, save Desktop configuration, enter exact QBW path, authorize test, generate QWC, import manually, leave Auto-Run off, Update Selected and inspect preview. End test window and remove diagnostic application from Web Connector. Use test copy first where possible; registration can modify authorization metadata. No accounting writes.

This is not complete C2.5: no persistent credentials, durable company identity, master persistence, approved writes dispatched, scheduler, all-item support, production entitlement integration or ShareFile. Offline CI is not real Frappe/QuickBooks testing. Existing legacy app and live site not modified by this commit.

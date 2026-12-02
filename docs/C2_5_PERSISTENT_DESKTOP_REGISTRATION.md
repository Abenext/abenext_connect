# Persistent customer-owned Desktop registration

New administrator route /connect-desktop: select existing customer-owned
Desktop configuration, enter canonical Windows QBW path, generate QWC and
one-time random password. Stable username and UUID OwnerID/FileID for each
company registration; password stored only as SHA-256 of high-entropy random
secret. Download QWC again without password; rotate or revoke from UI.
Manual/15/30/60 minute cadence uses existing saved setup frequency; Daily
not yet supported. Exact path reserved to one registration site-wide
(conservative; different customer PCs with same path require unique paths).
No automatic adoption or path reassignment. Configuration changes require
re-registering. Existing SOAP reader reuses fixed company verification and
master snapshot queries; shared site-wide active read session, no concurrent
Desktop sessions. Recheck registration generation, current company and
authorization on each callback. New registration stays inactive because
the published Connect tenant entitlement is absent. Operator flag alone
cannot grant access. No actual financial writes, persistent export jobs,
or production activation. Network rate limiting, QBWC compatibility,
shared-lock concurrency, permission and database tests required. No live
server changes. Latest OCR/extraction/mapping CI not confirmed.

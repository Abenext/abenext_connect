# Secure portal intake

Customer upload now stages exact validated bytes in a separate private
quarantine root (no download route). Metadata row is durable; rate/queue
limits are 5 per membership/hour, 25 per customer/day, 20 pending/site.
Existing storage quota and disk reserve also apply. Isolated scanner
executes in long worker before promotion. Worker rechecks the original
actor's membership, folder permission, scoped central grants, configuration,
token and digest; only verified private original and submission receipt
are accepted. Quarantine bytes are removed after verified promotion or
scanner rejection; interrupted entries require operator review. Crashes
can retain orphan quarantine bytes. Admin cleanup/recovery workflow,
request-size/rate-limit proxy configuration, Frappe integration tests,
worker isolation and scanner testing remain required. Portal entitlement
adapter denies all, and operator flags are not authorization. Never enable
uploads merely to simulate success. No live deployment.

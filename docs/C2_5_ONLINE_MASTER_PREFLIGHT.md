# Online master preflight

Read-only approved master preflight verifies current exact provider identity
and SyncToken on Modify; checks exact name against Customer/Vendor/Employee
or Account/Item in the configured realm. Service income account must be
active and have an income type. Names outside a deliberately narrow safe
character set need manual review. Query capabilities and provider-specific
default behavior must be tested on actual Intuit sandbox and production
company before dispatch. No writes, no claim, no acknowledgement. Existing
preflight DocType and operation journal reused. The shared lock is released
during provider lookups; approval and OAuth generation rechecked before
persisting. Read checks are not transactional uniqueness guarantees.
Central licensing, write-enabled Desktop registration, actual financial
posting, ShareFile transfers, live intake and customer activation remain
blocked. No main or live server changes. Official Intuit customer and data
query reference reviewed; not an actual API compatibility test.

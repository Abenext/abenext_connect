# C2 — offline master change checkpoint

Source reuse: owner-supplied abenext_client_portal.zip, verified SHA-256
8e163d8a2031045fda2362a1f6d71be7a94b6adf00e5960d2a00457875a52fbd.
Reviewed legacy master2way/core.py, records.py, transport.py and api.py.
This adds a single internal planning layer, reusing the existing read-only
QBXML module rather than creating another transport.

Implemented: validated Customer/Vendor/Account/Service Item Add/Mod drafts,
company-bound master and Income/OtherIncome identity checks, separate
requester/approver, reject and approval-content digest, read-only preflight
by name for Add and by ListID for Mod, eleven synthetic unit test methods.
No administrator self-approval exception. Account type changes and unsupported
service pricing modes are blocked.

Limitations: scope, actor and master identity are trusted inputs to this
pure internal layer, not proof of authentication or live provider verification.
The digest detects content changes under a trusted persistence layer; it is
not a signature or durable duplicate-request constraint. No public API,
database/DocTypes, live identity refresh, durable approval/replay prevention,
Add/Mod XML or external dispatch. All other item types require the later
verified patch and connector fixtures. Entitlements remain deny-only.
The server and legacy app are unchanged. Do not release to customers.

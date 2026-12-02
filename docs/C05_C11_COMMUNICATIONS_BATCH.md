# Communications batch — staging code only
Previous commit 3b132b4 passed CI. All five workstreams:
1. Dedicated Frappe Email Account prospective scheduler, stable cursor, max
   five records per account per tick; no direct mailbox connection, no old
   mail backfill, no sending. Scoped mail/chat/automation grants and flags.
2. Meta signed image/document media receipt, exact phone-number scoped
   metadata GET, bounded HTTPS download with fixed allowed hosts and no
   redirects, digest/MIME check, isolated screening, current scope and
   credential generation recheck before private storage. Explicit queue only.
   Twilio media download is not implemented; redirect/authentication needs
   separate verification. No actual download performed.
3. Engage local consent handoff; no call, call status import or invented API.
   Engage main 5882737 has isolated voice tests but no customer-scoped Connect
   handoff contract. The phone is an operator assertion; actual ownership and
   consent need independent verification.
4. One current-company timeline, eight source types, no raw call recording.
5. Central licensing visibility for all eleven frozen feature IDs, actual
   adapter stays deny-only. Platform b4ae956 / Server 9d0a4e6 implement
   AI-only v1; no approved Connect grant/usage contract. Do not call or
   reinterpret AI v1 as Connect licensing.

Meta references: https://www.postman.com/meta/whatsapp-business-platform/request/ptjyi84/retrieve-media-url
https://www.postman.com/meta/whatsapp-business-platform/request/zsq66eh/download-media
Actual Meta host, TLS public egress, Graph version/token, rate limits,
scanner, private quota and all cross-product endpoints must be verified on
staging. Media worker stores bytes only after scan, no public URLs.
No Server/Engage changes, no pull or deployment.

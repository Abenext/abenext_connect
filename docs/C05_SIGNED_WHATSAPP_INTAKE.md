# Signed WhatsApp text intake (not activated)

Company-owned channel and encrypted Frappe Password signing configuration;
Meta verification token is stored as a digest. Meta raw-byte HMAC-SHA256
and exact WABA/phone ID checks; Twilio official RequestValidator for
form callbacks, fixed configured HTTPS callback URL and exact AccountSid/To.
Twilio SDK must be installed and version-reviewed on the staging bench
before Twilio testing (lazy import fails closed if absent). No dependency
install in this change. Shared-key signature modes and JSON Twilio callbacks
not supported. Only text is saved; media and status events are not imported.
Mixed-number Meta delivery is rejected; use a dedicated callback/subscription
for each configured channel and verify provider routing before activation.
Bounded body/batch, duplicate provider IDs with digest comparison, durable
scoped records and explicit review. No automatic replies or outbound send.
Guest endpoint remains denied unless operator verification AND both scoped
central grants exist; current adapter denies all. Test actual Frappe raw body
handling, signature SDK, HTTPS proxy, provider delivery, proxy request limits,
retention, rate limits and central usage metering before activation.
No real account, credential or message was used; no server pull or deployment.

References:
https://developers.facebook.com/docs/graph-api/webhooks/getting-started
https://www.twilio.com/docs/usage/webhooks/webhooks-security
https://www.twilio.com/docs/messaging/guides/webhook-request

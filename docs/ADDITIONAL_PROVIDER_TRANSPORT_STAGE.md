# Additional WhatsApp provider transport stage
Five additional providers now have internal bounded HTTP send functions and
pure inbound normalizers. No public send/receive endpoint is connected in this
stage. Authentication: 360dialog documented Basic webhook headers; Infobip
subscription Basic authentication; Sinch raw-body HMAC + timestamp (durable
nonce replay storage still required). Vonage requires verified JWT signature
and payload hash; Gupshup requires provider-authorized ingress/IP allowlist
and dedicated app-to-sender binding. Normalizers are not authenticators.
Account access check is not proof of sender ownership. No live credentials,
messages, callbacks or runtime tests; no external operation performed.
Provider schemas, auth modes, exact sender linkage, service window, durable
dispatch/status reconciliation and central grant require acceptance.
References:
https://docs.360dialog.com/docs/messaging/webhook
https://docs.gupshup.io/docs/what-is-a-webhook
https://www.infobip.com/docs/subscriptions/manage/authentication-settings
https://developer.vonage.com/en/messages/technical-details
https://developers.sinch.com/docs/conversation/callbacks

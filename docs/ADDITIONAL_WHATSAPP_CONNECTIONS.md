# Additional provider connection diagnostics
Per-channel encrypted credential setup and documented read-only GET for five
additional providers. 360dialog health checks exact Meta phone ID, Gupshup
self-serve business resource, Infobip sender template inventory, Vonage
application Messages capability, Sinch application WhatsApp channel.
Resource access does NOT prove E.164 sender ownership or delivery. Only
sanitized summaries are returned. No redirects, arbitrary hosts, raw payload
storage or secret echo. Central scoped WhatsApp grant and operator verification
gate outbound diagnostic GETs. Live credentials, response schemas and
sender linkage must be tested before any activation. No live send/receive
adapter or bot dispatch for these five providers. Vonage/Sinch credentials
are for the documented read-only Basic auth checks, not assumed valid JWT
or OAuth send credentials. No server pull or external request made.
References:
https://docs.360dialog.com/partner/api-reference/messaging-health-status
https://docs.gupshup.io/reference/get-business-details
https://github.com/infobip/infobip-api-java-client/blob/master/whatsapp.md
https://developer.vonage.com/en/api/application.v2
https://developers.sinch.com/docs/conversation/api-reference/conversation/app

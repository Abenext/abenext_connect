# WhatsApp outbound and provider request adapters
All seven providers have phone-number session text request builders. Meta
and Twilio have explicit scoped send API, current durable recipient consent
and signed opt-out suppression, provider service-window validation, no
retry, and operation journal. Meta acceptance is not delivery: signed
account/phone/recipient/message status reconciles the journal. Twilio
readback proves provider acceptance; live delivery callbacks still needed.
No automatic bot send, templates, bulk marketing, or BSUID support.
Additional five providers have protocol builders only, not live credentials,
signed inbound callbacks, send activation or verification. 
Official references:
https://docs.360dialog.com/docs/messaging-api/api-reference/messages
https://docs.gupshup.io/reference/session-text-message
https://www.infobip.com/docs/whatsapp/manage-integration/usernames-and-user-ids
https://developer.vonage.com/en/api/messages
https://developers.sinch.com/docs/conversation/channel-support/whatsapp/message-support
All actual sends remain blocked by central grants and unverified flags.
No real calls, sends or deployment. Consent audit, expiry, revocation,
provider timestamp, callback races, DB/lease recovery and live tests needed.

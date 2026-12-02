# WhatsApp provider selection and local bot
Meta and Twilio retain their existing signed receive preparation. 360dialog,
Gupshup, Infobip, Vonage and Sinch are selectable customer-scoped sender
registrations only (E.164 business number, not provider credential).
No new provider callback or dispatch adapter is enabled. Never route these
providers through Meta or Twilio signing verification. Each adapter requires
its own documented credentials, authenticated callbacks, delivery/consent
policy, tests and central entitlement before live use.

WhatsApp Bot Studio: per-channel revisioned configuration, language label,
welcome/fallback/human handover text, up to six keyword/number menu options,
reply, human handover and portal guidance actions. Local fictional preview
only, opt-out and handover suppress further simulated replies until explicit
test reset. No real conversation state, automatic replies, AI generation,
customer lookup, portal permission change or actual handover. Language label
does not translate user-entered text. A live bot requires durable recipient
consent/opt-out state, verified timestamp, licensed dispatch and independently
verified handover. No deployment or migration run.

Provider references:
https://docs.360dialog.com/
https://console-docs.gupshup.io/docs/whatsapp-business-api
https://www.infobip.com/docs/whatsapp/whatsapp-over-api
https://developer.vonage.com/en/messages/technical-details
https://developers.sinch.com/docs/conversation/channel-support/whatsapp

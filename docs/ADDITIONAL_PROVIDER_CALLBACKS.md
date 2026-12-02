# Additional provider callbacks
Dedicated scoped settings and deny-by-default receive route for 360dialog,
Infobip, Vonage and Sinch. Basic auth supported only for the documented
360dialog callback headers and Infobip notification profile; Vonage HS256
JWT requires exact app/account, fresh iat, jti and raw-body hash (PyJWT
runtime dependency required), Sinch HMAC validates exact raw bytes and
fresh timestamp/nonce. Durable nonce/message dedupe and exact channel
identity checks before persistence. All callbacks require approved central
grants and explicit verified channel allowlist; current adapter denies.
No Gupshup public callback until trusted ingress is approved. No delivery
receipt processing or automatic outbound dispatch for additional providers.
Require HTTPS, reverse proxy limits, credential/secret rotation, nonce
retention strategy, provider test fixtures and real signed deliveries before
activation. No external request or deployment was performed.
References: https://developer.vonage.com/en/getting-started/concepts/webhooks
https://developers.sinch.com/docs/conversation/callbacks
https://docs.360dialog.com/docs/messaging/webhook
https://www.infobip.com/docs/subscriptions/manage/authentication-settings

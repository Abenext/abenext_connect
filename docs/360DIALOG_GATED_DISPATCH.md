# 360dialog gated single reply
Authenticated callback generation and provider connection generation stored
with each newly received message. Historical messages without those fields
cannot authorize a 360dialog send. One explicitly consented reply, exact
phone channel and signed/authenticated inbound timestamp, current phone
health, central grants, opt-out check and verified-channel allowlist.
Commit Dispatched before HTTP send. Acceptance remains unknown in journal
until an authenticated sent/delivered/read status matches exact recipient,
channel, remote ID and callback/credential generation; no automatic retry.
Failed statuses require reconciliation. Current deny-only grants block live
activation. Other four additional provider dispatches remain internal
transport only (Gupshup ingress, Infobip timestamp, Vonage/Sinch verified
service window and status/identity evidence still pending).
Provider requires HTTPS and prompt callback acknowledgment; worker/lock
latency and real callback schema must be tested before enabling.
Reference: https://docs.360dialog.com/docs/messaging/webhook
https://docs.360dialog.com/partner/api-reference/messaging-health-status
No live test, message or deployment.

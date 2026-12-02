# Twilio media and send transport
Signed incoming callback produces exact account/message/media identifiers;
no arbitrary URL downloads. Use separate API key SID/secret, check inbound
message ownership, media metadata and fixed HTTPS content endpoint, reject
redirects; bounded PDF/PNG/JPEG goes through existing isolated scanner and
private draft workflow. Twilio supplies no signed checksum: calculate local
checksum after fetch, not a provider assertion. Live media test pending.
Internal send and readback helpers use exact recipient, provider timestamp
and 24-hour service window, distinguish accepted from delivered. Not bound
to live send: durable consent/revocation, opt-out, provider status journal,
central grants and actual staging verification are required. No Meta send
adapter in this commit. No actual requests. Reference:
https://www.twilio.com/docs/messaging/api/media-resource

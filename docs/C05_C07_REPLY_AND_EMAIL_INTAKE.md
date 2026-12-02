# Blocked WhatsApp outbox and explicit email text intake

Fix offline CI import failure by using dict for the already unique Twilio
form fields; duplicate names are still rejected. Actual Twilio SDK remains
required for real signature tests. WhatsApp reply proposals derive exact
recipient from a verified incoming record, require explicit consent and
a documented evidence reference, and reserve one Pending operation per
original. No outbound API or automatic retries. Provider timestamp is not
currently stored; receipt time is NOT service-window evidence. A verified
provider timestamp, approved template handling outside the 24-hour window,
real consent/revocation verification, central grant and transport tests
remain necessary before enabling sends.
Email uses Frappe v15 Communication fields, exact mapped enabled incoming
Email Account, explicit dedicated mailbox/message ownership confirmation,
central scoped grants and verification flag. Only text_content imported;
no HTML fallback, attachments, automatic polling or sending. Historical
plain text records without text_content must remain unimported. Dedicated
mailbox ownership and actual Frappe intake need staging verification.
No secure attachment handling is implemented by this batch; attachments
remain unavailable. No server deployment. Reference:
https://www.twilio.com/docs/whatsapp/key-concepts

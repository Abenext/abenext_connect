"""Owner commissioning: import one independently verified inbound Twilio text.
No commercial entitlement, guest route, automatic intake or outgoing send.
"""
import frappe
from abenext_connect import customer_api as c
from abenext_connect.finance import desktop_probe as probe
from . import api, webhook_api as web, webhook_policy as policy
from . import media_api, twilio_transport as twilio

def _context(company_scope, channel):
    ch, owner, company, cfg = web._context(company_scope, channel)
    if ch.provider != "Twilio WhatsApp":
        raise ValueError("Select a Twilio WhatsApp channel")
    webhook, credential = web._setting(ch), media_api._setting(ch)
    if not web._current(webhook,ch,owner,company,cfg) or not credential:
        raise ValueError("Save the current Twilio account and API key first")
    api._bound(credential,company_scope)
    if credential.channel != ch.name or int(credential.channel_revision) != int(ch.revision):
        raise ValueError("Credential scope changed")
    fence = (ch.name, int(ch.revision), ch.identity, owner.name, company.name,
             cfg.name, str(cfg.modified), webhook.name, int(webhook.generation),
             webhook.provider_account, credential.name, int(credential.generation),
             credential.api_key_sid)
    return ch,owner,company,cfg,webhook,credential,fence

@frappe.whitelist(methods=["POST"])
def import_message(company_scope, channel, sender, message_sid, confirmation):
    probe._admin()
    if confirmation != "AUTHORIZE_ONE_REAL_INBOUND_TWILIO_TEXT":
        raise ValueError("Confirm authorized real message import")
    twilio.address(sender)
    twilio.sid(message_sid,"SM|MM")
    with probe._lock():
        ch,owner,company,cfg,webhook,credential,fence = _context(company_scope,channel)
        account, recipient, key = webhook.provider_account,ch.identity,credential.api_key_sid
        secret = credential.get_password("access_token")
    # Read exactly one provider record. No message list or unrelated account data.
    row = twilio.original(account,recipient,sender,message_sid,key,secret)
    if str(row.get("num_media")) != "0":
        raise ValueError("Only text messages without media are supported")
    event = policy.message(message_sid,sender,row.get("body"))
    with probe._lock():
        ch,owner,company,cfg,_,_,current = _context(company_scope,channel)
        if current != fence:
            raise ValueError("Configuration changed during provider verification")
        name = c.rules.key("connect-inbound",ch.name,message_sid)
        if frappe.db.exists(web.MESSAGE,name):
            old = c._get(web.MESSAGE,name)
            api._bound(old,company_scope)
            if int(old.channel_revision) != int(ch.revision):
                raise ValueError("Existing message requires review")
        web._persist([event],ch,owner,company,cfg)
        return {"name":name,"provider_verified":True,"imported":True,
                "sent":False,"automatic_receive_enabled":False}

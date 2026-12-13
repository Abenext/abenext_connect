"""Bounded owner commissioning for one Twilio channel and recipient."""
import time
import frappe
from abenext_connect import customer_api as c
from abenext_connect.finance import desktop_probe as probe
from . import api, webhook_api as web, webhook_policy as policy
from . import media_api, twilio_transport as twilio, licensing

def _context(company_scope, channel):
    ch, owner, company, cfg = web._context(company_scope, channel)
    licensing.require(owner,company,"connect.whatsapp","connect.chat")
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
        # Read one exact provider record under a central receive grant.
        row = licensing.receive(owner,company,ch,cfg,"commissioning-import",
            {"sid":message_sid,"generation":int(webhook.generation)},
            lambda:twilio.original(account,recipient,sender,message_sid,key,secret))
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


TTL = 3600

def _window_key(channel):
    return "abenext_connect:twilio_commissioning:" + channel

def require_window(company_scope,channel,recipient):
    ch,owner,company,cfg,webhook,credential,fence = _context(company_scope,channel)
    state = probe._cache().get_value(_window_key(ch.name))
    if (not isinstance(state,dict) or state.get("fence")!=list(fence)
        or state.get("recipient")!=recipient or not webhook.requested
        or not isinstance(state.get("expires"),int) or state["expires"]<=int(time.time())):
        raise PermissionError("Current owner commissioning window required")
    return ch,owner,company,cfg,webhook,credential,fence

def available(company_scope,channel,recipient):
    try:
        require_window(company_scope,channel,recipient)
        return True
    except Exception:
        return False

def _callback_url(channel):
    return web.protocol.site_origin(frappe.conf.get("host_name"),frappe.local.site)+"/api/method/abenext_connect.communications.live_twilio.receive?channel="+channel

@frappe.whitelist(methods=["POST"])
def arm(company_scope,channel,recipient,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_HOUR_TWILIO_COMMISSIONING":
        raise ValueError("Explicit owner authorization required")
    twilio.address(recipient)
    with probe._lock():
        ch,owner,company,cfg,webhook,credential,fence=_context(company_scope,channel)
        if not webhook.requested:raise ValueError("Request signed receive first")
        url=_callback_url(ch.name)
        probe._cache().set_value(_window_key(ch.name),
            {"fence":list(fence),"recipient":recipient,"expires":int(time.time())+TTL},expires_in_sec=TTL)
        return {"callback_url":url,"expires_in":TTL,"automatic_send":False}

@frappe.whitelist(methods=["POST"])
def disarm(company_scope,channel):
    probe._admin()
    with probe._lock():
        ch,owner,company,cfg=web._context(company_scope,channel)
        if ch.provider!="Twilio WhatsApp":raise ValueError("Twilio channel required")
        probe._cache().delete_value(_window_key(ch.name))
    return {"enabled":False}

@frappe.whitelist(allow_guest=True,methods=["POST"])
def receive(**kwargs):
    try:
        req=frappe.request
        channel=req.args.get("channel","")
        if (not probe._valid(channel,64) or req.query_string!=("channel="+channel).encode("ascii")
            or req.mimetype!="application/x-www-form-urlencoded"
            or not req.content_length or req.content_length>policy.MAX_BODY):
            return web._response("Invalid event",400)
        if req.headers.get("X-Twilio-Signature-Algorithm") or req.headers.get("X-Twilio-Signing-Key-Sid"):
            return web._response("Unsupported signing mode",400)
        with probe._lock():
            state=probe._cache().get_value(_window_key(channel))
            if not isinstance(state,dict):raise PermissionError("Window closed")
            ch=c._get(api.CHANNEL,channel)
            recipient=state.get("recipient")
            ch,owner,company,cfg,webhook,credential,fence=require_window(ch.company_scope,channel,recipient)
            secret=webhook.get_password("signing_secret")
            account=webhook.provider_account;destination=ch.identity
        events=policy.twilio(req.get_data(cache=True),req.headers.get("X-Twilio-Signature"),
            secret,_callback_url(channel),account,destination,include_media=True)
        if len(events)!=1 or "media_id" in events[0] or events[0]["sender_address"]!=recipient:
            raise PermissionError("Only the authorized sender and text are supported")
        with probe._lock():
            ch,owner,company,cfg,webhook,credential,current=require_window(ch.company_scope,channel,recipient)
            if current!=fence:raise PermissionError("Configuration changed")
            licensing.signed_batch(owner,company,ch,cfg,int(webhook.generation),events,
                lambda:web._persist(events,ch,owner,company,cfg))
        return web._response("<Response/>",mimetype="text/xml")
    except (PermissionError,ValueError,TypeError):
        frappe.db.rollback()
        return web._response("Receive unavailable",403)
    except Exception:
        frappe.db.rollback()
        return web._response("Receive unavailable",503)

@frappe.whitelist(methods=["POST"])
def send_reply(company_scope,draft,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_COMMISSIONING_REPLY":
        raise ValueError("Confirm one consented real reply")
    from . import send_api
    return send_api._send(company_scope,draft,commissioning=True)


@frappe.whitelist(methods=["GET"])
def status(company_scope,channel):
    probe._admin()
    with probe._lock():
        ch,owner,company,cfg=web._context(company_scope,channel)
        if ch.provider!="Twilio WhatsApp":raise ValueError("Twilio channel required")
        state=probe._cache().get_value(_window_key(ch.name))
        recipient=state.get("recipient") if isinstance(state,dict) else None
        enabled=bool(recipient and available(company_scope,channel,recipient))
        return {"enabled":enabled,"recipient":recipient if enabled else "",
                "callback_url":_callback_url(ch.name) if enabled else "",
                "expires_in":max(0,state["expires"]-int(time.time())) if enabled else 0,
                "automatic_send":False}

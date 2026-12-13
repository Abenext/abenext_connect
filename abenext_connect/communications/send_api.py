"""Explicit single Meta/Twilio service reply, centrally gated, no bot auto-send."""
import time
import frappe
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from . import licensing
from abenext_connect.licensing_v2 import usage as licensed_usage
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import approval_policy as rules
from abenext_connect.sync import store,dispatch
from abenext_connect.sync.reconcile import Scope
from . import api,webhook_api as web,reply_api as replies,reply_policy,media_api,consent_api,meta_send,twilio_transport as twilio

def _context(company_scope,draft,*,commissioning=False):
    row=c._get(replies.DOCTYPE,draft)
    owner,company,cfg=api._bound(row,company_scope)
    source=c._get(web.MESSAGE,row.inbound)
    ch=c._get(api.CHANNEL,row.channel)
    api._bound(source,company_scope);api._bound(ch,company_scope)
    if row.status!="Prepared - blocked" or source.channel!=ch.name or source.provider!=ch.provider or source.sender_address!=row.recipient or int(row.channel_revision)!=int(ch.revision) or int(source.channel_revision)!=int(ch.revision):
        raise ValueError("Reply scope changed")
    original={k:source.get(k) for k in ("provider_message_id","sender_address","message_text")}
    if source.get("provider_epoch"):original["provider_epoch"]=source.provider_epoch
    values=reply_policy.prepare(row.recipient,row.body,row.consent_note,True)
    if rules.fingerprint(original)!=source.digest or rules.fingerprint(values,source.digest,ch.name,int(ch.revision),str(cfg.modified))!=row.digest:
        raise ValueError("Frozen reply changed")
    # Commissioning never bypasses the commercial gate.
    licensing.require(owner,company,"connect.whatsapp","connect.chat","connect.whatsapp.send")
    if commissioning:
        from . import live_twilio
        live_twilio.require_window(company_scope,ch.name,row.recipient)
        if ch.provider!="Twilio WhatsApp":raise ValueError("Twilio only")
    else:
        for feature in ("connect.whatsapp","connect.chat"):guard.require_scope(feature,owner.name,company.name)
        if frappe.conf.get("abenext_connect_whatsapp_send_verified") is not True:raise ValueError("Send infrastructure not verified")
    webhook=web._setting(ch);credential=media_api._setting(ch)
    if not credential or (not commissioning and not web._effective(webhook,ch,owner,company,cfg)):raise ValueError("Current provider setup required")
    api._bound(credential,company_scope)
    if credential.channel!=ch.name or int(credential.channel_revision)!=int(ch.revision):raise ValueError("Provider credential changed")
    generation=consent_api.require(ch,company,row.recipient,row.consent_note)
    scope=Scope(owner.name,"whatsapp_reply",ch.name,"Message",source.name)
    if row.operation_key!=c.rules.key("whatsapp-reply-operation",row.name):raise ValueError("Operation identity differs")
    return row,source,ch,webhook,credential,scope,generation

@frappe.whitelist(methods=["POST"])
def send(company_scope,draft,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_CONSENTED_WHATSAPP_REPLY":raise ValueError("Confirm one reply")
    return _send(company_scope,draft)


def _send(company_scope,draft,*,commissioning=False):
    probe._admin()
    with probe._lock():
        row,source,ch,webhook,credential,scope,generation=_context(company_scope,draft,commissioning=commissioning)
        secret=credential.get_password("access_token")
        # Central usage fences are required even for the commissioning path.
        # No provider submit may be retried after an uncertain result.
        args=dict(customer=row.customer,company_scope=row.company_scope,
            feature="connect.whatsapp.send",action="send",operation_id=row.operation_key,
            payload={"reply_digest":row.digest,"provider":ch.provider,"channel":ch.name,
                "channel_revision":int(ch.revision),"credential_generation":int(credential.generation)},units=1)
        reservation={"name":None}
        def reserve_send(_evidence=None):
            reservation["name"]=licensed_usage.reserve(**args)
        def metered_send(invoke):
            return licensed_usage.execute_reserved(reservation["name"],args,invoke,before_invoke=authorize)
        def authorize():
            live=_context(company_scope,draft,commissioning=commissioning)
            if live[0].digest!=row.digest or live[3].generation!=webhook.generation or live[4].generation!=credential.generation or live[-1]!=generation:raise ValueError("Authorization changed")
        owner,company,cfg=api._bound(row,company_scope)
        if ch.provider=="Twilio WhatsApp":
            def preflight():
                return licensing.receive(owner,company,ch,cfg,"reply-preflight",
                    {"reply_digest":row.digest,"generation":int(webhook.generation)},
                    lambda:twilio.reply_preflight(webhook.provider_account,ch.identity,row.recipient,source.provider_message_id,row.body,credential.api_key_sid,secret,int(time.time())))
            def readback(fields,ack):
                proof=licensing.receive(owner,company,ch,cfg,"reply-readback",
                    {"reply_digest":row.digest,"remote_id":ack},
                    lambda:twilio.verify_send(webhook.provider_account,ack,fields,credential.api_key_sid,secret))
                # Keep draft status unchanged until final authorize() completes.
                frappe.db.set_value(replies.DOCTYPE,row.name,{"remote_id":proof["id"],"provider_status":proof["status"],"webhook_generation":str(webhook.generation)})
                return proof["accepted"]
            result=dispatch.execute(journal=dispatch.FrappeJournal(),operation=row.operation_key,scope=scope,
                authorize=authorize,preflight=preflight,reserve=reserve_send,
                transmit=lambda fields:metered_send(lambda:twilio.send(webhook.provider_account,fields,credential.api_key_sid,secret)),read_back=readback)
            status=frappe.db.get_value(replies.DOCTYPE,row.name,"provider_status")
            frappe.db.set_value(replies.DOCTYPE,row.name,"status",_twilio_label(status));frappe.db.commit()
            return {"accepted":True,"delivery_verified":status in ("delivered","read")}
        if ch.provider!="Meta WhatsApp" or not reply_policy.service_window(int(source.provider_epoch or 0),int(time.time())):
            raise ValueError("Verified Meta service window required")
        authorize()
        op=store.ensure(row.operation_key,scope)
        if op.state!="Pending":raise ValueError("Never retry an existing dispatch")
        reserve_send()
        authorize()
        op=store.ensure(row.operation_key,scope)
        if op.state!="Pending":raise ValueError("Never retry an existing dispatch")
        op=store.acquire(row.operation_key,scope,op.version)
        op=store.advance(row.operation_key,scope,op.lease,op.version,"dispatch");frappe.db.commit()
        try:
            identity=metered_send(lambda:meta_send.send(ch.identity,credential.graph_version,row.recipient,row.body,secret))
            frappe.db.set_value(replies.DOCTYPE,row.name,{"remote_id":identity,"provider_status":"accepted","status":"Accepted - delivery pending",
                "webhook_generation":str(webhook.generation)})
            store.advance(row.operation_key,scope,op.lease,op.version,"timeout");frappe.db.commit()
            return {"accepted":True,"delivery_verified":False,"reconciliation_pending":True}
        except Exception:
            frappe.db.rollback()
            try:
                store.advance(row.operation_key,scope,op.lease,op.version,"timeout")
                frappe.db.set_value(replies.DOCTYPE,row.name,"status","Unknown outcome");frappe.db.commit()
            except Exception:frappe.db.rollback()
            raise ValueError("Unknown outcome; do not retry") from None

def meta_status(events,webhook,ch,owner,company,cfg):
    """Only invoked inside verified Meta callback and site lock."""
    if ch.provider!="Meta WhatsApp":return
    rank={"accepted":0,"sent":1,"delivered":2,"read":3}
    for event in events:
        rows=frappe.get_all(replies.DOCTYPE,filters={"channel":ch.name,"customer":owner.name,"company_scope":company.name,
            "configuration_revision":str(cfg.modified),"remote_id":event["provider_message_id"]},fields=["name"],limit_page_length=2)
        if len(rows)!=1:continue
        row=c._get(replies.DOCTYPE,rows[0].name)
        if row.recipient!=event["recipient"] or row.webhook_generation!=str(webhook.generation):continue
        status=event["status_event"]
        if row.provider_status=="failed":continue
        if status=="failed":
            if rank.get(row.provider_status,0)<2:
                frappe.db.set_value(replies.DOCTYPE,row.name,{"provider_status":"failed","status":"Provider failed"})
            continue
        if rank[status]<rank.get(row.provider_status,0):continue
        source=c._get(web.MESSAGE,row.inbound)
        api._bound(source,company.name)
        scope=Scope(owner.name,"whatsapp_reply",ch.name,"Message",source.name)
        op=store.ensure(row.operation_key,scope)
        if op.state=="Unknown outcome":
            store.advance(row.operation_key,scope,op.lease,op.version,"verified_applied")
        elif op.state!="Succeeded":continue
        frappe.db.set_value(replies.DOCTYPE,row.name,{"provider_status":status,"status":status.title()})


def _twilio_label(status):
    if status in ("failed","undelivered","canceled"):return "Provider failed"
    if status in ("sent","delivered","read"):return status.title()
    return "Accepted - delivery pending"


@frappe.whitelist(methods=["POST"])
def refresh_twilio_delivery(company_scope,draft):
    """Read an existing provider message only; never send or retry."""
    probe._admin()
    with probe._lock():
        row=c._get(replies.DOCTYPE,draft)
        owner,company,cfg=api._bound(row,company_scope)
        source=c._get(web.MESSAGE,row.inbound)
        ch=c._get(api.CHANNEL,row.channel)
        api._bound(source,company_scope);api._bound(ch,company_scope)
        if (ch.provider!="Twilio WhatsApp" or source.provider!=ch.provider
            or source.channel!=ch.name or source.sender_address!=row.recipient
            or int(row.channel_revision)!=int(ch.revision)
            or int(source.channel_revision)!=int(ch.revision)
            or not row.remote_id or not row.provider_status):
            raise ValueError("Current Twilio reply required")
        for feature in ("connect.whatsapp","connect.chat"):
            guard.require_scope(feature,owner.name,company.name)
        if frappe.conf.get("abenext_connect_whatsapp_send_verified") is not True:
            raise ValueError("Provider infrastructure not verified")
        webhook=web._setting(ch);credential=media_api._setting(ch)
        if not web._current(webhook,ch,owner,company,cfg) or not credential:
            raise ValueError("Current provider configuration required")
        api._bound(credential,company_scope)
        if (credential.channel!=ch.name or int(credential.channel_revision)!=int(ch.revision)
            or str(webhook.generation)!=row.webhook_generation):
            raise ValueError("Provider scope changed; review required")
        original={k:source.get(k) for k in ("provider_message_id","sender_address","message_text")}
        if source.get("provider_epoch"):original["provider_epoch"]=source.provider_epoch
        values=reply_policy.prepare(row.recipient,row.body,row.consent_note,True)
        if (rules.fingerprint(original)!=source.digest
            or rules.fingerprint(values,source.digest,ch.name,int(ch.revision),str(cfg.modified))!=row.digest
            or row.operation_key!=c.rules.key("whatsapp-reply-operation",row.name)):
            raise ValueError("Frozen reply changed")
        if frappe.db.get_value(store.DOCTYPE,row.operation_key,"state")!="Succeeded":
            raise ValueError("Existing operation requires separate reconciliation")
        op=store.ensure(row.operation_key,Scope(owner.name,"whatsapp_reply",ch.name,"Message",source.name))
        if op.state!="Succeeded":raise ValueError("Operation state changed")
        fields={"From":twilio.address(ch.identity),"To":twilio.address(row.recipient),"Body":row.body}
        proof=licensing.receive(owner,company,ch,cfg,"delivery-status",
            {"reply_digest":row.digest,"remote_id":row.remote_id},
            lambda:twilio.delivery_status(webhook.provider_account,row.remote_id,fields,
                                    credential.api_key_sid,credential.get_password("access_token")))
        for feature in ("connect.whatsapp","connect.chat"):
            guard.require_scope(feature,owner.name,company.name)
        status=twilio.next_delivery_status(row.provider_status,proof["status"])
        frappe.db.set_value(replies.DOCTYPE,row.name,{"provider_status":status,"status":_twilio_label(status)})
        frappe.db.commit()
        return {"status":status,"delivery_verified":status in ("delivered","read"),"resent":False}

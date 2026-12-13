"""One explicitly authorized 360dialog reply; default deny.

Provider acceptance remains Unknown outcome until authenticated status
evidence proves the exact message. Never retry an uncertain dispatch.
"""
import json
import time
import frappe
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard, usage
from . import licensing
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import approval_policy as rules
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope
from . import api,reply_api as replies,reply_policy,consent_api,extra_receive_api as receive
from . import extra_transport as transport,provider_connection as provider

def _context(company_scope,draft):
    row=c._get(replies.DOCTYPE,draft)
    owner,company,cfg=api._bound(row,company_scope)
    source=c._get(receive.web.MESSAGE,row.inbound)
    api._bound(source,company_scope)
    ch,_,_,_,conn,_,callback=receive._context(company_scope,row.channel)
    if ch.provider!="360dialog WhatsApp" or source.provider!=ch.provider or row.status!="Prepared - blocked" or source.channel!=ch.name or source.sender_address!=row.recipient or int(source.channel_revision)!=int(ch.revision) or int(row.channel_revision)!=int(ch.revision):
        raise ValueError("Current 360dialog reply required")
    receive._gate(ch,owner,company,conn,callback)
    if int(source.extra_connection_generation or 0)!=int(conn.generation) or int(source.extra_callback_generation or 0)!=int(callback.generation):
        raise ValueError("Original callback generation differs")
    verified=frappe.conf.get("abenext_connect_360dialog_send_channels")
    if frappe.conf.get("abenext_connect_whatsapp_send_verified") is not True or frappe.conf.get("abenext_connect_360dialog_send_verified") is not True or not isinstance(verified,list) or ch.name not in verified:
        raise ValueError("Channel send acceptance not verified")
    for feature in ("connect.whatsapp","connect.chat","connect.whatsapp.send"):guard.require_scope(feature,owner.name,company.name)
    original={k:source.get(k) for k in ("provider_message_id","sender_address","message_text")}
    if source.provider_epoch:original["provider_epoch"]=source.provider_epoch
    if rules.fingerprint(original)!=source.digest:raise ValueError("Source differs")
    values=reply_policy.prepare(row.recipient,row.body,row.consent_note,True)
    if rules.fingerprint(values,source.digest,ch.name,int(ch.revision),str(cfg.modified))!=row.digest:
        raise ValueError("Frozen reply differs")
    if not reply_policy.service_window(int(source.provider_epoch or 0),int(time.time())):
        raise ValueError("Current provider service window required")
    consent=consent_api.require(ch,company,row.recipient,row.consent_note)
    scope=Scope(owner.name,"whatsapp_reply",ch.name,"Message",source.name)
    if row.operation_key!=c.rules.key("whatsapp-reply-operation",row.name):raise ValueError("Operation differs")
    return row,ch,conn,callback,scope,consent

@frappe.whitelist(methods=["POST"])
def send(company_scope,draft,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_CONSENTED_WHATSAPP_REPLY":raise ValueError("Confirm one reply")
    with probe._lock():
        row,ch,conn,callback,scope,consent=_context(company_scope,draft)
        secret=conn.get_password("credential")
        settings=json.loads(conn.settings_json)
        owner,company,cfg=api._bound(row,company_scope)
        health=licensing.receive(owner,company,ch,cfg,"provider-health",{"reply":row.digest,"generation":int(conn.generation)},
            lambda:provider.check(ch.provider,ch.identity,settings,secret))
        if health!="Phone ID matched; messaging health AVAILABLE":raise ValueError("Current phone health unavailable")
        current=_context(company_scope,draft)
        if current[0].digest!=row.digest or int(current[2].generation)!=int(conn.generation) or int(current[3].generation)!=int(callback.generation) or current[-1]!=consent:
            raise ValueError("Authorization changed")
        # Validate request before claiming. Provider operation may not be retried.
        transport.request(ch.provider,ch.identity,row.recipient,row.body,settings,secret)
        op=store.ensure(row.operation_key,scope)
        if op.state!="Pending":raise ValueError("Existing operation requires reconciliation")
        args=dict(customer=owner.name,company_scope=company.name,
            feature="connect.whatsapp.send",action="send",operation_id=row.operation_key,
            payload={"reply_digest":row.digest,"provider":ch.provider,"channel":ch.name,
                "channel_revision":int(ch.revision),"credential_generation":int(conn.generation)},units=1)
        grant=usage.reserve(**args)
        op=store.ensure(row.operation_key,scope)
        if op.state!="Pending":raise ValueError("Existing operation requires reconciliation")
        op=store.acquire(row.operation_key,scope,op.version)
        op=store.advance(row.operation_key,scope,op.lease,op.version,"dispatch");frappe.db.commit()
        try:
            def authorize():
                current=_context(company_scope,draft)
                if current[0].digest!=row.digest or int(current[2].generation)!=int(conn.generation) or int(current[3].generation)!=int(callback.generation) or current[-1]!=consent:
                    raise ValueError("Authorization changed")
            proof=usage.execute_reserved(grant,args,
                lambda:transport.send(ch.provider,ch.identity,row.recipient,row.body,settings,secret),
                before_invoke=authorize)
            frappe.db.set_value(replies.DOCTYPE,row.name,{"remote_id":proof["id"],"provider_status":"accepted",
                "status":"Accepted - delivery pending","webhook_generation":str(callback.generation),
                "extra_connection_generation":int(conn.generation)})
            store.advance(row.operation_key,scope,op.lease,op.version,"timeout");frappe.db.commit()
            return {"accepted":True,"delivery_verified":False,"reconciliation_pending":True}
        except Exception:
            frappe.db.rollback()
            try:
                store.advance(row.operation_key,scope,op.lease,op.version,"timeout")
                frappe.db.set_value(replies.DOCTYPE,row.name,"status","Unknown outcome");frappe.db.commit()
            except Exception:frappe.db.rollback()
            raise ValueError("Unknown provider outcome; do not retry") from None

def status_events(events,ch,owner,company,cfg,conn,callback):
    if ch.provider!="360dialog WhatsApp":return
    rank={"accepted":0,"sent":1,"delivered":2,"read":3}
    for event in events:
        rows=frappe.get_all(replies.DOCTYPE,filters={"channel":ch.name,"customer":owner.name,"company_scope":company.name,
            "configuration_revision":str(cfg.modified),"remote_id":event["provider_message_id"]},fields=["name"],limit_page_length=2)
        if len(rows)!=1:continue
        row=c._get(replies.DOCTYPE,rows[0].name)
        if row.recipient!=event["recipient"] or row.webhook_generation!=str(callback.generation) or int(row.extra_connection_generation or 0)!=int(conn.generation):continue
        api._bound(row,company.name)
        status=event["status_event"]
        if row.provider_status=="failed":continue
        if status=="failed":
            if rank.get(row.provider_status,0)<2:
                frappe.db.set_value(replies.DOCTYPE,row.name,{"provider_status":"failed","status":"Provider failed"})
            continue
        if rank[status]<rank.get(row.provider_status,0):continue
        source=c._get(receive.web.MESSAGE,row.inbound)
        api._bound(source,company.name)
        if source.channel!=ch.name or source.sender_address!=row.recipient:raise ValueError("Source differs")
        scope=Scope(owner.name,"whatsapp_reply",ch.name,"Message",source.name)
        op=store.ensure(row.operation_key,scope)
        if op.state=="Unknown outcome":store.advance(row.operation_key,scope,op.lease,op.version,"verified_applied")
        elif op.state!="Succeeded":continue
        frappe.db.set_value(replies.DOCTYPE,row.name,{"provider_status":status,"status":status.title()})

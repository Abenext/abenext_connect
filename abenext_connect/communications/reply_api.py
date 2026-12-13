"""Prepare a single blocked reply for a verified inbound message. No send."""
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import draft_api as drafts, approval_policy as rules
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope
from . import api, webhook_api as web, reply_policy as policy

DOCTYPE="Abenext Connect Reply Draft"


def _view(row):
    channel=frappe.db.get_value(api.CHANNEL,row.channel,["provider","customer","company_scope","configuration","configuration_revision","revision"],as_dict=True)
    provider=channel.provider if channel else ""
    current=bool(channel and channel.customer==row.customer and channel.company_scope==row.company_scope
        and channel.configuration==row.configuration and channel.configuration_revision==row.configuration_revision
        and int(channel.revision)==int(row.channel_revision))
    journal_state=frappe.db.get_value(store.DOCTYPE,row.operation_key,"state") or ""
    can_send=(provider in ("Meta WhatsApp","Twilio WhatsApp","360dialog WhatsApp") and row.status=="Prepared - blocked" and frappe.conf.get("abenext_connect_whatsapp_send_verified") is True
        and all(guard.scoped_available(feature,row.customer,row.company_scope) for feature in ("connect.whatsapp","connect.chat","connect.whatsapp.send"))
        and journal_state=="Pending"
        and (provider!="360dialog WhatsApp" or frappe.conf.get("abenext_connect_360dialog_send_verified") is True))
    refresh=(provider=="Twilio WhatsApp" and bool(row.remote_id and row.webhook_generation and row.provider_status)
        and frappe.conf.get("abenext_connect_whatsapp_send_verified") is True
        and all(guard.scoped_available(feature,row.customer,row.company_scope) for feature in ("connect.whatsapp","connect.chat"))
        and journal_state=="Succeeded")
    from . import live_twilio
    commissioning=(current and provider=="Twilio WhatsApp" and row.status=="Prepared - blocked"
        and journal_state=="Pending"
        and guard.scoped_available("connect.whatsapp.send",row.customer,row.company_scope)
        and live_twilio.available(row.company_scope,row.channel,row.recipient))
    return {"name":row.name,"inbound":row.inbound,"recipient":row.recipient,"delivery_refresh_enabled":bool(current and refresh),
        "commissioning_send_enabled":bool(current and commissioning),"channel":row.channel,"prepared_at":str(row.prepared_at or ""),
        "journal_state":journal_state,"delivery_state":policy.delivery_state(row.status,row.provider_status,journal_state,current),
        "provider":provider,"body":row.body,"status":row.status,"operation_key":row.operation_key,
        "dispatch_enabled":bool(current and can_send),"provider_timestamp_verified":False,"remote_id":row.remote_id or "","provider_status":row.provider_status or ""}


@frappe.whitelist(methods=["POST"])
def prepare(company_scope,inbound,body,consent_note,consent):
    probe._admin()
    with probe._lock():
        source=c._get(web.MESSAGE,inbound)
        owner,company,cfg=api._bound(source,company_scope)
        ch=c._get(api.CHANNEL,source.channel)
        api._bound(ch,company_scope)
        if source.provider!=ch.provider or int(source.channel_revision)!=int(ch.revision) or source.provider not in ("Meta WhatsApp","Twilio WhatsApp","360dialog WhatsApp"):
            frappe.throw("Original channel differs.",frappe.PermissionError)
        original={k:source.get(k) for k in ("provider_message_id","sender_address","message_text")}
        if source.get("provider_epoch"):original["provider_epoch"]=source.provider_epoch
        if rules.fingerprint(original)!=source.digest:
            frappe.throw("Original message integrity differs.",frappe.ValidationError)
        values=drafts._validate(policy.prepare,source.sender_address,body,consent_note,consent)
        name=c.rules.key("reply-draft",source.name)
        digest=rules.fingerprint(values,source.digest,ch.name,int(ch.revision),str(cfg.modified))
        if frappe.db.exists(DOCTYPE,name):
            row=c._get(DOCTYPE,name)
            api._bound(row,company_scope)
            if row.digest!=digest:
                frappe.throw("A reply already exists for this original message.",frappe.ValidationError)
            return _view(row)
        scope=Scope(owner.name,"whatsapp_reply",ch.name,"Message",source.name)
        operation=c.rules.key("whatsapp-reply-operation",name)
        journal=store.ensure(operation,scope)
        if journal.state!="Pending":frappe.throw("Operation already requires review.",frappe.ValidationError)
        row=c._insert(DOCTYPE,name,{**values,"customer":owner.name,"company_scope":company.name,
            "configuration":cfg.name,"configuration_revision":str(cfg.modified),"channel":ch.name,
            "channel_revision":int(ch.revision),"inbound":source.name,"digest":digest,
            "operation_key":operation,"status":"Prepared - blocked","prepared_by":frappe.session.user,
            "prepared_at":now_datetime()})
        frappe.db.commit()
        return _view(row)


@frappe.whitelist(methods=["GET"])
def outbox(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    return [_view(frappe.get_doc(DOCTYPE,r.name)) for r in frappe.get_all(DOCTYPE,
        filters={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
                 "configuration_revision":str(cfg.modified)},fields=["name"],order_by="creation desc",limit_page_length=100)]

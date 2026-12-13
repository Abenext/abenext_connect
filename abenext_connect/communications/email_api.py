"""Explicitly selected existing Frappe email import, no mailbox polling.

No HTML, file access, attachment exposure, email sending or guest endpoint.
"""
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import draft_api as drafts, approval_policy as rules
from . import api, email_policy as policy

DOCTYPE="Abenext Connect Email Import"


def _context(company_scope,channel):
    ch=c._get(api.CHANNEL,channel)
    owner,company,cfg=api._bound(ch,company_scope)
    if ch.provider!="Frappe Email" or not ch.email_account:
        frappe.throw("Select mapped email channel.",frappe.ValidationError)
    account=frappe.get_doc("Email Account",ch.email_account)
    if not account.enable_incoming or (account.email_id or "").casefold()!=ch.identity:
        frappe.throw("Email Account changed or incoming disabled.",frappe.ValidationError)
    return ch,owner,company,cfg


def _view(row):
    return {"name":row.name,"sender":row.sender,"subject":row.subject,"text":row.body,
        "status":row.status,"source":"Imported Frappe email text","attachments_imported":False}


@frappe.whitelist(methods=["POST"])
def received_candidates(company_scope,channel,confirmation):
    """Select recent existing received mail from the exact dedicated account."""
    probe._admin()
    if confirmation!="CONFIRM_DEDICATED_MAILBOX_AND_MESSAGE_OWNERSHIP":
        frappe.throw("Confirm dedicated mailbox and message ownership.",frappe.ValidationError)
    with probe._lock():
        ch,owner,company,cfg=_context(company_scope,channel)
        # This is a local ACL-checked read of already received mail.
        if frappe.conf.get("abenext_connect_email_intake_verified") is not True:
            frappe.throw("Email intake infrastructure not verified.",frappe.PermissionError)
        records=frappe.get_all("Communication",filters={"email_account":ch.email_account,
            "sent_or_received":"Received","communication_medium":"Email","communication_type":"Communication"},
            fields=["name"],order_by="creation desc,name desc",limit_page_length=50)
        result=[]
        for record in records:
            source=frappe.get_doc("Communication",record.name).as_dict()
            try:
                item=policy.candidate(source,ch.email_account)
            except ValueError:
                continue
            key=c.rules.key("connect-email-import",ch.name,source["message_id"])
            existing=frappe.db.get_value(DOCTYPE,key,["digest","channel_revision","configuration_revision"],as_dict=True)
            item["status"]="Ready to import"
            if existing:
                item["status"]="Already imported" if (existing.digest==rules.fingerprint(policy.evidence(source,ch.email_account))
                    and int(existing.channel_revision)==int(ch.revision) and existing.configuration_revision==str(cfg.modified)) else "Review required"
            result.append(item)
        return {"rows":result,"checked":len(records),"limited":len(records)==50}


@frappe.whitelist(methods=["POST"])
def import_received(company_scope,channel,communication,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_DEDICATED_MAILBOX_AND_MESSAGE_OWNERSHIP":
        frappe.throw("Confirm dedicated mailbox and message ownership.",frappe.ValidationError)
    with probe._lock():
        ch,owner,company,cfg=_context(company_scope,channel)
        guard.require_scope("connect.mail",owner.name,company.name)
        guard.require_scope("connect.chat",owner.name,company.name)
        if frappe.conf.get("abenext_connect_email_intake_verified") is not True:
            frappe.throw("Email intake infrastructure not verified.",frappe.PermissionError)
        return _import_current(ch,owner,company,cfg,communication,frappe.session.user)


def _import_current(ch,owner,company,cfg,communication,actor):
    # Internal path only: local write of already-received Frappe mail.
    # No message meter or external mailbox request here.
    guard.require_scope("connect.mail",owner.name,company.name)
    guard.require_scope("connect.chat",owner.name,company.name)
    if not isinstance(communication,str) or not 1<=len(communication)<=140:
        frappe.throw("Select exact Communication ID.",frappe.ValidationError)
    source=frappe.get_doc("Communication",communication)
    values=drafts._validate(policy.evidence,source.as_dict(),ch.email_account)
    name=c.rules.key("connect-email-import",ch.name,values["message_id"])
    digest=rules.fingerprint(values)
    if frappe.db.exists(DOCTYPE,name):
        row=c._get(DOCTYPE,name)
        api._bound(row,company.name)
        if row.digest!=digest or row.channel!=ch.name or int(row.channel_revision)!=int(ch.revision):
            frappe.throw("Message ID already exists with different content.",frappe.ValidationError)
        return _view(row)
    if frappe.db.count(DOCTYPE,{"customer":owner.name})>=1000:
        frappe.throw("Email retention limit reached.",frappe.ValidationError)
    row=c._insert(DOCTYPE,name,{**values,"customer":owner.name,"company_scope":company.name,
        "configuration":cfg.name,"configuration_revision":str(cfg.modified),"channel":ch.name,
        "channel_revision":int(ch.revision),"communication":source.name,"digest":digest,
        "status":"Imported","imported_by":actor,"imported_at":now_datetime()})
    frappe.db.commit()
    return _view(row)


@frappe.whitelist(methods=["GET"])
def inbox(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    return [_view(frappe.get_doc(DOCTYPE,r.name)) for r in frappe.get_all(DOCTYPE,
        filters={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified)},fields=["name"],order_by="creation desc",limit_page_length=100)]

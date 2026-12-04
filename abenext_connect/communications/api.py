"""Administrator-only scoped channel setup and synthetic inbox rehearsal."""
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import draft_api as drafts, approval_policy as rules
from . import policy

CHANNEL="Abenext Connect Channel"
SAMPLE="Abenext Connect Inbox Sample"


def _scope(company_scope):
    company=c._active(c._get(c.COMPANY,company_scope))
    owner=c._active(c._get(c.CUSTOMER,company.customer))
    cfg=frappe.get_doc(probe.DOCTYPE,company.configuration)
    return owner,company,cfg


def _bound(row,company_scope):
    owner,company,cfg=_scope(company_scope)
    if (row.customer!=owner.name or row.company_scope!=company.name
        or row.configuration!=cfg.name or row.configuration_revision!=str(cfg.modified)):
        frappe.throw("Channel scope changed; review configuration.",frappe.PermissionError)
    return owner,company,cfg


def _view(row):
    return {"name":row.name,"provider":row.provider,"identity":row.identity,
            "email_account":row.email_account or "","revision":int(row.revision),
            "dispatch_enabled":False,"provider_verified":False,
            "adapter_status":policy.provider_status(row.provider)}


@frappe.whitelist(methods=["GET"])
def email_accounts():
    probe._admin()
    return frappe.get_all("Email Account",fields=["name","email_id","enable_incoming","enable_outgoing"],
        order_by="name asc",limit_page_length=100)


@frappe.whitelist(methods=["GET"])
def channels(company_scope):
    probe._admin()
    owner,company,cfg=_scope(company_scope)
    rows=frappe.get_all(CHANNEL,filters={"customer":owner.name,"company_scope":company.name,
        "configuration":cfg.name,"configuration_revision":str(cfg.modified)},fields=["name"],limit_page_length=100)
    return [_view(frappe.get_doc(CHANNEL,r.name)) for r in rows]


@frappe.whitelist(methods=["POST"])
def configure(company_scope,provider,identity="",email_account="",confirmation=None):
    probe._admin()
    if confirmation!="CONFIRM_TEST_CHANNEL_OWNERSHIP":
        frappe.throw("Confirm channel belongs to selected company.",frappe.ValidationError)
    with probe._lock():
        owner,company,cfg=_scope(company_scope)
        if provider=="Frappe Email":
            identity=frappe.db.get_value("Email Account",email_account,"email_id") or ""
        values=drafts._validate(policy.channel,provider,identity,email_account)
        # One identity per provider across customer scopes; one Frappe
        # mailbox per company. No silent transfer of a channel.
        name=c.rules.key("connect-channel",provider,values["identity"])
        if provider=="Frappe Email":
            other=frappe.db.get_value(CHANNEL,{"email_account":email_account},"name")
            if other and other!=name:
                frappe.throw("Email account already assigned under another identity.",frappe.ValidationError)
        if frappe.db.exists(CHANNEL,name):
            row=c._get(CHANNEL,name)
            _bound(row,company_scope)
            if row.email_account!=values["email_account"] and provider=="Frappe Email":
                frappe.throw("Existing channel account cannot be reassigned.",frappe.ValidationError)
            return _view(row)
        row=c._insert(CHANNEL,name,{**values,"customer":owner.name,"company_scope":company.name,
            "configuration":cfg.name,"configuration_revision":str(cfg.modified),"revision":1,
            "changed_by":frappe.session.user,"changed_at":now_datetime()})
        frappe.db.commit()
        return _view(row)


def _sample_view(row):
    return {"name":row.name,"channel":row.channel,"reference":row.sample_reference,
        "sender":row.sender_label,"text":row.message_text,"status":row.status,
        "recorded_at":str(row.recorded_at),"source":"Synthetic local sample"}


@frappe.whitelist(methods=["POST"])
def create_sample(company_scope,channel,reference,sender,text,confirmation):
    probe._admin()
    if confirmation!="FICTIONAL_LOCAL_SAMPLE_ONLY":
        frappe.throw("Only fictional test messages are accepted.",frappe.ValidationError)
    values=drafts._validate(policy.sample,reference,sender,text)
    with probe._lock():
        ch=c._get(CHANNEL,channel)
        owner,company,cfg=_bound(ch,company_scope)
        name=c.rules.key("connect-inbox-sample",ch.name,values["sample_reference"])
        digest=rules.fingerprint(values)
        if frappe.db.exists(SAMPLE,name):
            row=c._get(SAMPLE,name)
            _bound(row,company_scope)
            if row.channel!=ch.name or row.digest!=digest or int(row.channel_revision)!=int(ch.revision):
                frappe.throw("Sample reference already used with different evidence.",frappe.ValidationError)
            return _sample_view(row)
        if frappe.db.count(SAMPLE,{"company_scope":company.name})>=100:
            frappe.throw("Local synthetic inbox limit reached.",frappe.ValidationError)
        row=c._insert(SAMPLE,name,{**values,"customer":owner.name,"company_scope":company.name,
            "configuration":cfg.name,"configuration_revision":str(cfg.modified),"channel":ch.name,
            "channel_revision":int(ch.revision),"digest":digest,"status":"New",
            "created_by":frappe.session.user,"recorded_at":now_datetime()})
        frappe.db.commit()
        return _sample_view(row)


@frappe.whitelist(methods=["GET"])
def inbox(company_scope):
    probe._admin()
    owner,company,cfg=_scope(company_scope)
    rows=frappe.get_all(SAMPLE,filters={"customer":owner.name,"company_scope":company.name,
        "configuration":cfg.name,"configuration_revision":str(cfg.modified)},
        fields=["name"],order_by="creation desc",limit_page_length=100)
    return [_sample_view(frappe.get_doc(SAMPLE,r.name)) for r in rows]


@frappe.whitelist(methods=["POST"])
def mark_reviewed(company_scope,sample):
    probe._admin()
    with probe._lock():
        row=c._get(SAMPLE,sample)
        _bound(row,company_scope)
        ch=c._get(CHANNEL,row.channel)
        _bound(ch,company_scope)
        if int(row.channel_revision)!=int(ch.revision):
            frappe.throw("Channel revision changed.",frappe.ValidationError)
        if row.status=="New":
            frappe.db.set_value(SAMPLE,row.name,{"status":"Reviewed","reviewed_by":frappe.session.user,
                "reviewed_at":now_datetime()})
            frappe.db.commit()
        return _sample_view(frappe.get_doc(SAMPLE,row.name))


@frappe.whitelist(methods=["POST"])
def delete_channel(company_scope, channel, expected_revision, confirmation):
    """Remove an unused registration, never a connected account or its history."""
    probe._admin()
    if confirmation != "DELETE_UNUSED_CONNECT_CHANNEL":
        frappe.throw("Explicit confirmation required.", frappe.ValidationError)
    with probe._lock():
        row = c._get(CHANNEL, channel)
        _bound(row, company_scope)
        if str(row.revision) != str(expected_revision):
            return {"deleted": False, "reason": "Channel changed. Refresh the list."}
        reason = c._linked_record_blocker(CHANNEL, row.name, {"channel", "channel_id"})
        if reason:
            return {"deleted": False, "reason": reason}
        frappe.delete_doc(CHANNEL, row.name, ignore_permissions=True)
        frappe.db.commit()
    return {"deleted": True}

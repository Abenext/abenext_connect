"""Manually supplied authorized email attachment, quarantined and screened.

The operator supplies bytes; no remote media fetch or arbitrary File access.
An attachment receipt is not proof of automatic provider extraction.
"""
import base64
import secrets
from datetime import timedelta
import frappe
from abenext_connect.licensing_v2 import guard
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.files import private_storage as files, storage_api as storage
from abenext_connect.intelligence import draft_api as drafts, draft_policy
from abenext_connect.intelligence.full_extract import scan_original
from abenext_connect.intelligence.ocr_sandbox import sandbox_runner, ScreeningRejected
from . import api, email_api

DOCTYPE="Abenext Connect Communication Attachment"
ACTIVE=("Queued","Screening","Interrupted - review")


def _scope(company_scope,email_import):
    source=c._get(email_api.DOCTYPE,email_import)
    owner,company,cfg=api._bound(source,company_scope)
    ch,_,_,_=email_api._context(company_scope,source.channel)
    if source.status!="Imported" or int(source.channel_revision)!=int(ch.revision):
        raise ValueError("Email source is not current")
    for feature in ("connect.mail","connect.documents","connect.chat"):
        guard.require_scope(feature,owner.name,company.name)
    settings=storage._policy(owner.name)
    if not (settings and settings.enabled and storage._operator_ready()
        and frappe.conf.get("abenext_connect_email_intake_verified") is True
        and frappe.conf.get("abenext_connect_communication_attachment_verified") is True
        and frappe.conf.get("abenext_connect_full_ocr_verified") is True
        and frappe.conf.get("abenext_connect_ocr_worker_enabled") is True):
        raise ValueError("Private storage and isolated screening must be verified")
    return owner,company,cfg,ch,settings


def _view(row):
    return {"name":row.name,"email_import":row.email_import,"filename":row.filename,
        "size":int(row.byte_count),"status":row.status,"draft":row.draft or "",
        "source":"Operator-supplied attachment; not fetched from provider"}


@frappe.whitelist(methods=["POST"])
def submit(company_scope,email_import,filename,content_base64,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_EXACT_AUTHORIZED_EMAIL_ATTACHMENT":
        frappe.throw("Confirm exact source and authorized attachment.",frappe.ValidationError)
    with probe._lock():
        owner,company,cfg,ch,settings=drafts._validate(_scope,company_scope,email_import)
        name,mime,raw,digest=drafts._validate(draft_policy.validate_original,filename,content_base64)
        identity=c.rules.key("comm-attachment",email_import,digest)
        if frappe.db.exists(DOCTYPE,identity):
            row=c._get(DOCTYPE,identity)
            api._bound(row,company_scope)
            if row.email_import!=email_import or row.channel!=ch.name or row.content_digest!=digest:
                frappe.throw("Receipt differs.",frappe.PermissionError)
            return _view(row)
        now=now_datetime()
        if (frappe.db.count(DOCTYPE,{"customer":owner.name,"creation":[">=",now-timedelta(days=1)]})>=10
                or frappe.db.count(DOCTYPE,{"status":["in",list(ACTIVE)]})>=10):
            frappe.throw("Attachment queue limit reached.",frappe.ValidationError)
        # Include both intake queues when reserving customer storage.
        queued=[]
        for table in (DOCTYPE,"Abenext Connect Portal Intake"):
            queued.extend(frappe.get_all(table,filters={"customer":owner.name,"status":["in",list(ACTIVE)]},
                fields=["byte_count"],limit_page_length=31))
        if len(queued)>30:frappe.throw("Outstanding storage reservations require review.",frappe.ValidationError)
        count,used=storage._usage(owner.name)
        files.check_quota(count+len(queued),used+sum(int(x.byte_count) for x in queued),len(raw),
            int(settings.max_documents),int(settings.max_mib))
        files.store(frappe.get_site_path("private"),owner.name,company.name,identity,raw,digest,root=files.QUARANTINE_ROOT)
        token=secrets.token_hex(32)
        row=c._insert(DOCTYPE,identity,{"customer":owner.name,"company_scope":company.name,
            "configuration":cfg.name,"configuration_revision":str(cfg.modified),"email_import":email_import,
            "channel":ch.name,"channel_revision":int(ch.revision),"filename":name,"media_type":mime,
            "content_digest":digest,"byte_count":len(raw),"status":"Queued","token":token,
            "submitted_by":frappe.session.user,"submitted_at":now})
        frappe.db.commit()
        try:
            frappe.enqueue("abenext_connect.communications.attachment_api.run",queue="long",timeout=120,intake=identity,token=token)
        except Exception:
            frappe.db.set_value(DOCTYPE,identity,{"status":"Interrupted - review","token":"","finished_at":now_datetime()})
            frappe.db.commit()
        return _view(c._get(DOCTYPE,identity))


def _state(intake,token,status):
    row=c._get(DOCTYPE,intake)
    if row.status!=status or row.token!=token:raise ValueError("Attachment fence changed")
    owner,company,cfg,ch,_=_scope(row.company_scope,row.email_import)
    if (row.customer!=owner.name or row.configuration!=cfg.name or row.configuration_revision!=str(cfg.modified)
            or row.channel!=ch.name or int(row.channel_revision)!=int(ch.revision)
            or row.submitted_by!="Administrator" or not frappe.db.get_value("User",row.submitted_by,"enabled")):
        raise ValueError("Attachment authorization changed")
    return row,cfg


def _raw(row):
    return files.read(frappe.get_site_path("private"),row.customer,row.company_scope,row.name,
        int(row.byte_count),row.content_digest,root=files.QUARANTINE_ROOT)


def _clear(row):
    try:files.clear_quarantine(frappe.get_site_path("private"),row.customer,row.company_scope,row.name,
            int(row.byte_count),row.content_digest)
    except (ValueError,OSError):pass


def _failure(intake,token,status):
    with probe._lock():
        row=c._get(DOCTYPE,intake)
        if row.status not in ("Queued","Screening") or row.token!=token:return
        frappe.db.set_value(DOCTYPE,row.name,{"status":status,"token":"","finished_at":now_datetime()})
        frappe.db.commit()
        if status=="Rejected":_clear(row)


def run(intake,token):
    if not probe._valid(intake,64) or not probe._valid(token,64):return
    try:
        with probe._lock():
            row,cfg=_state(intake,token,"Queued")
            raw=_raw(row)
            frappe.db.set_value(DOCTYPE,row.name,"status","Screening")
            frappe.db.commit()
        scan_original(raw,runner=sandbox_runner)
        with probe._lock():
            row,cfg=_state(intake,token,"Screening")
            name,mime,checked,digest=draft_policy.validate_original(row.filename,base64.b64encode(raw).decode("ascii"))
            if checked!=_raw(row) or digest!=row.content_digest or mime!=row.media_type:
                raise ValueError("Scanned evidence changed")
            doc=drafts.persist_original(cfg,name,mime,checked,digest)
            if doc.storage_customer!=row.customer or doc.storage_company!=row.company_scope:
                raise ValueError("Verified private storage required")
            frappe.db.set_value(DOCTYPE,row.name,{"status":"Imported","token":"","draft":doc.name,"finished_at":now_datetime()})
            frappe.db.commit()
            _clear(row)
    except ScreeningRejected:
        frappe.db.rollback()
        _failure(intake,token,"Rejected")
    except Exception:
        frappe.db.rollback()
        _failure(intake,token,"Interrupted - review")


@frappe.whitelist(methods=["GET"])
def history(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    return [_view(c._get(DOCTYPE,row.name)) for row in frappe.get_all(DOCTYPE,filters={
        "customer":owner.name,"company_scope":company.name,"configuration":cfg.name},
        fields=["name"],order_by="creation desc",limit_page_length=100)]

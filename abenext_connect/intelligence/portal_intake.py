"""Customer-scoped quarantine -> isolated scan -> verified private original.

No public direct access to quarantine. Requires central grants, actual
scanner, verified backup/private storage, bounded queue and rate limits.
Central receive grants fence new submissions; membership and licence are rechecked before promotion.
"""
import base64
import secrets
from datetime import timedelta
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c, portal_admin as admin
from abenext_connect.licensing_v2 import guard, usage
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.files import private_storage as files, storage_api as storage
from . import draft_api as drafts, draft_policy, intake_policy as policy
from .full_extract import scan_original
from .ocr_sandbox import sandbox_runner, ScreeningRejected

DOCTYPE="Abenext Connect Portal Intake"


def ready(customer):
    settings=storage._policy(customer)
    return bool(settings and settings.enabled and storage._operator_ready()
        and frappe.conf.get("abenext_connect_portal_intake_verified") is True
        and frappe.conf.get("abenext_connect_full_ocr_verified") is True
        and frappe.conf.get("abenext_connect_ocr_worker_enabled") is True)


def _scope(row):
    # Use explicit persisted actor, not worker session impersonation.
    from abenext_connect import portal_api
    customer,company,member=portal_api._context(row.membership,row.submitted_by,write=True)
    record=portal_api._folder(row.folder,customer,company,member,upload=True)
    guard.require_scope("connect.documents",customer.name,company.name)
    cfg=frappe.get_doc(probe.DOCTYPE,company.configuration)
    if (not ready(customer.name) or row.customer!=customer.name or row.company_scope!=company.name
        or row.configuration!=cfg.name or row.configuration_revision!=str(cfg.modified)):
        raise ValueError("Intake authorization or configuration changed")
    return customer,company,member,record,cfg


def submit(customer,company,member,folder,actor,filename,content_base64):
    # Caller holds site lock, checked membership and authorization already.
    if not ready(customer.name):raise ValueError("Secure intake not verified")
    guard.require_scope("connect.portal",customer.name,company.name)
    guard.require_scope("connect.documents",customer.name,company.name)
    cfg=frappe.get_doc(probe.DOCTYPE,company.configuration)
    name,mime,raw,digest=drafts._validate(draft_policy.validate_original,filename,content_base64)
    identity=c.rules.key("portal-intake",member.name,folder.name,str(cfg.modified),digest)
    if frappe.db.exists(DOCTYPE,identity):
        row=frappe.get_doc(DOCTYPE,identity)
        if row.submitted_by!=actor or row.customer!=customer.name or row.company_scope!=company.name:
            raise ValueError("Intake scope differs")
        return {"receipt":identity,"status":row.status,"duplicate":True}
    now=now_datetime()
    hourly=frappe.db.count(DOCTYPE,{"membership":member.name,"creation":[">=",now-timedelta(hours=1)]})
    daily=frappe.db.count(DOCTYPE,{"customer":customer.name,"creation":[">=",now-timedelta(days=1)]})
    pending=frappe.db.count(DOCTYPE,{"status":["in",["Queued","Screening","Interrupted - review"]]})
    if not policy.allowed(hourly,daily,pending):
        raise ValueError("Secure intake limit reached; contact administrator")
    settings=storage._policy(customer.name)
    count,used=storage._usage(customer.name)
    queued=[]
    for table in (DOCTYPE,"Abenext Connect Communication Attachment"):
        queued.extend(frappe.get_all(table,filters={"customer":customer.name,"status":["in",["Queued","Screening","Interrupted - review"]]},
            fields=["byte_count"],limit_page_length=31))
    if len(queued)>30:raise ValueError("Outstanding storage reservations require review")
    files.check_quota(count+len(queued),used+sum(int(x.byte_count) for x in queued),len(raw),
        int(settings.max_documents),int(settings.max_mib))
    args=dict(customer=customer.name,company_scope=company.name,feature="connect.portal",
        action="receive",operation_id=c.rules.key("portal-receive-v2",identity),
        payload={"receipt":identity,"membership":member.name,"folder":folder.name,
                 "revision":str(cfg.modified),"content_digest":digest,"size":len(raw)})
    def persist():
        return _queue_intake(customer,company,member,folder,actor,cfg,identity,name,mime,raw,digest,now)
    return usage.execute(**args,invoke=persist)


def _queue_intake(customer,company,member,folder,actor,cfg,identity,name,mime,raw,digest,now):
    guard.require_scope("connect.portal",customer.name,company.name)
    guard.require_scope("connect.documents",customer.name,company.name)
    files.store(frappe.get_site_path("private"),customer.name,company.name,identity,raw,digest,root=files.QUARANTINE_ROOT)
    token=secrets.token_hex(32)
    c._insert(DOCTYPE,identity,{"customer":customer.name,"company_scope":company.name,
        "membership":member.name,"folder":folder.name,"configuration":cfg.name,
        "configuration_revision":str(cfg.modified),"filename":name,"media_type":mime,
        "content_digest":digest,"byte_count":len(raw),"status":"Queued","token":token,
        "submitted_by":actor,"submitted_at":now})
    frappe.db.commit()
    try:
        frappe.enqueue("abenext_connect.intelligence.portal_intake.run",queue="long",timeout=120,intake=identity,token=token)
    except Exception:
        frappe.db.set_value(DOCTYPE,identity,{"status":"Interrupted - review","token":"","finished_at":now_datetime()})
        frappe.db.commit()
        return {"receipt":identity,"status":"Interrupted - review","duplicate":False}
    return {"receipt":identity,"status":"Queued","duplicate":False}


def _state(intake,token,expected):
    row=c._get(DOCTYPE,intake)
    if row.status!=expected or row.token!=token:raise ValueError("Intake fence changed")
    return row


def _raw(row):
    return files.read(frappe.get_site_path("private"),row.customer,row.company_scope,row.name,
        int(row.byte_count),row.content_digest,root=files.QUARANTINE_ROOT)


def _finish_failure(intake,token,status):
    with probe._lock():
        row=c._get(DOCTYPE,intake)
        if row.status not in ("Queued","Screening") or row.token!=token:return
        frappe.db.set_value(DOCTYPE,row.name,{"status":status,"token":"","finished_at":now_datetime()})
        frappe.db.commit()
        # Retain interrupted bytes for explicit operator recovery. Rejected
        # bytes are not promoted or downloadable. Remove only exact bytes.
        if status=="Rejected":
            try:files.clear_quarantine(frappe.get_site_path("private"),row.customer,row.company_scope,row.name,int(row.byte_count),row.content_digest)
            except (ValueError,OSError):pass


def run(intake,token):
    if not probe._valid(intake,64) or not probe._valid(token,64):return
    try:
        with probe._lock():
            row=_state(intake,token,"Queued")
            _scope(row)
            raw=_raw(row)
            frappe.db.set_value(DOCTYPE,row.name,"status","Screening")
            frappe.db.commit()
        scan_original(raw,runner=sandbox_runner)
        with probe._lock():
            row=_state(intake,token,"Screening")
            customer,company,member,folder,cfg=_scope(row)
            name,mime,checked,digest=draft_policy.validate_original(row.filename,base64.b64encode(raw).decode("ascii"))
            if not policy.can_promote(row.status,row.token,token,str(cfg.modified),row.configuration_revision,digest,row.content_digest):
                raise ValueError("Scanned evidence changed")
            if _raw(row)!=checked:raise ValueError("Quarantine bytes changed")
            doc=drafts.persist_original(cfg,name,mime,checked,digest)
            if doc.storage_customer!=customer.name or doc.storage_company!=company.name:
                raise ValueError("Verified private storage required")
            receipt=c.rules.key("portal-submission",member.name,folder.name,str(cfg.modified),digest)
            if not frappe.db.exists(admin.RECEIPT,receipt):
                c._insert(admin.RECEIPT,receipt,{"customer":customer.name,"company_scope":company.name,
                    "membership":member.name,"folder":folder.name,"draft":doc.name,"filename":name,
                    "content_digest":digest,"byte_count":len(raw),"configuration_revision":str(cfg.modified),
                    "submitted_by":row.submitted_by,"submitted_at":row.submitted_at})
            frappe.db.set_value(DOCTYPE,row.name,{"status":"Received","token":"","receipt":receipt,"finished_at":now_datetime()})
            frappe.db.commit()
            try:files.clear_quarantine(frappe.get_site_path("private"),row.customer,row.company_scope,row.name,int(row.byte_count),row.content_digest)
            except (ValueError,OSError):pass
    except ScreeningRejected:
        frappe.db.rollback()
        _finish_failure(intake,token,"Rejected")
    except Exception:
        frappe.db.rollback()
        _finish_failure(intake,token,"Interrupted - review")

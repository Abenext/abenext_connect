"""Customer portal endpoints. All remain denied until central licensing exists.

Session identity, exact membership, explicit folder and grant scope enforced
independently of the entitlement check. No administrator draft APIs exposed.
"""
import frappe
from . import customer_api as c
from . import entitlements
from . import portal_policy as policy
from . import portal_admin as admin
from .finance import desktop_probe as probe
from .intelligence import draft_api as drafts
from .intelligence import draft_policy as draft_policy
from .files import storage_api as storage

PAGE=25


def _actor():
    actor=frappe.session.user
    if not c._user_enabled(actor):
        frappe.throw("Customer portal access denied.",frappe.PermissionError)
    return actor


def _context(membership,actor):
    member=c._get(c.MEMBER,membership)
    company=c._get(c.COMPANY,member.company_scope)
    customer=c._get(c.CUSTOMER,company.customer)
    if not policy.member_allowed(actor,customer.as_dict(),company.as_dict(),member.as_dict(),c._user_enabled(actor)):
        frappe.throw("Customer portal access denied.",frappe.PermissionError)
    entitlements.require_scoped("connect.portal",customer.name,company.name)
    return customer,company,member


def _folder(folder,customer,company,member,upload=False):
    record=c._get(admin.FOLDER,folder)
    if not policy.folder_allowed(record.as_dict(),customer.as_dict(),company.as_dict(),member.as_dict(),upload=upload):
        frappe.throw("Folder access denied.",frappe.PermissionError)
    return record


def _upload_ready(customer):
    settings=storage._policy(customer.name)
    # No generic scan flag: an actual isolated scanner is not integrated yet.
    # Deny public intake until an approved malware/quarantine pipeline exists.
    return False


@frappe.whitelist(methods=["GET"])
def access_status():
    actor=_actor()
    # Only the signed-in user receives a generic readiness explanation.
    return {"available":False,"message":"Customer portal login succeeded. Central Connect entitlement is not yet available. Contact your administrator.","upload_available":False}


@frappe.whitelist(methods=["GET"])
def companies(start=0):
    actor=_actor()
    start=drafts._validate(policy.offset,start)
    # Until the central contract exists, do not enumerate membership data.
    entitlements.require_feature("connect.portal")
    rows=frappe.get_all(c.MEMBER,filters={"member":actor,"enabled":1},fields=["name"],
        order_by="name asc",limit_start=start,limit_page_length=PAGE+1)
    result=[]
    for row in rows[:PAGE]:
        try:
            customer,company,member=_context(row.name,actor)
        except frappe.PermissionError:
            continue
        result.append({"membership":member.name,"customer":customer.customer_name,"company":company.company_name})
    return {"items":result,"next":start+PAGE if len(rows)>PAGE else None}


@frappe.whitelist(methods=["GET"])
def folders(membership):
    actor=_actor()
    customer,company,member=_context(membership,actor)
    rows=frappe.get_all(admin.FOLDER,filters={"membership":member.name,"customer":customer.name,
        "company_scope":company.name,"enabled":1},fields=["name","folder_name","allow_upload"],
        order_by="folder_name asc",limit_page_length=100)
    return [{"name":"","folder_name":"Shared documents","allow_upload":False}]+[
        {"name":row.name,"folder_name":row.folder_name,"allow_upload":bool(row.allow_upload and _upload_ready(customer))}
        for row in rows]


@frappe.whitelist(methods=["GET"])
def documents(membership,folder="",start=0):
    actor=_actor()
    customer,company,member=_context(membership,actor)
    start=drafts._validate(policy.offset,start)
    if folder:
        _folder(folder,customer,company,member)
    filters={"membership":member.name,"customer":customer.name,"company_scope":company.name,"enabled":1}
    filters["folder"]=folder if folder else ["is","not set"]
    rows=frappe.get_all(c.GRANT,filters=filters,fields=["name"],order_by="name asc",
        limit_start=start,limit_page_length=PAGE+1)
    output=[]
    for row in rows[:PAGE]:
        try:
            doc=c.permitted_original(row.name,actor)
        except frappe.PermissionError:
            continue
        output.append({"grant":row.name,"filename":doc.original_name,"document_type":doc.document_type,
                       "size":doc.byte_count,"status":doc.review_status})
    return {"items":output,"next":start+PAGE if len(rows)>PAGE else None}


@frappe.whitelist(methods=["GET"])
def download(grant):
    actor=_actor()
    row=c._get(c.GRANT,grant)
    customer,company,member=_context(row.membership,actor)
    if row.folder:
        _folder(row.folder,customer,company,member)
    return drafts._original_response(c.permitted_original(row.name,actor))


@frappe.whitelist(methods=["POST"])
def upload(membership,folder,filename,content_base64,confirmation):
    actor=_actor()
    if confirmation!="AUTHORIZED_CUSTOMER_DOCUMENT":
        frappe.throw("Confirm authorization to submit this document.",frappe.ValidationError)
    with probe._lock():
        customer,company,member=_context(membership,actor)
        record=_folder(folder,customer,company,member,upload=True)
        entitlements.require_scoped("connect.documents",customer.name,company.name)
        if not _upload_ready(customer):
            frappe.throw("Customer uploads are not activated; isolated malware screening is required.",frappe.PermissionError)
        # Future gated path; currently unreachable. Do not enable until
        # scanning, quarantine and rate limits are implemented and tested.
        cfg=frappe.get_doc(probe.DOCTYPE,company.configuration)
        name,mime,raw,digest=drafts._validate(draft_policy.validate_original,filename,content_base64)
        receipt=c.rules.key("portal-submission",member.name,record.name,str(cfg.modified),digest)
        if not frappe.db.exists(admin.RECEIPT,receipt):
            doc=drafts.persist_original(cfg,name,mime,raw,digest)
            if doc.storage_customer!=customer.name or doc.storage_company!=company.name:
                frappe.throw("Verified private storage required.",frappe.PermissionError)
            c._insert(admin.RECEIPT,receipt,{"customer":customer.name,"company_scope":company.name,
                "membership":member.name,"folder":record.name,"draft":doc.name,"filename":name,
                "content_digest":digest,"byte_count":len(raw),"configuration_revision":str(cfg.modified),
                "submitted_by":actor,"submitted_at":frappe.utils.now_datetime()})
            frappe.db.commit()
        # Never disclose whether another member or administrator previously
        # submitted identical bytes, or their accounting review.
    return {"receipt":receipt,"status":"Received"}


@frappe.whitelist(methods=["GET"])
def submissions(membership,folder,start=0):
    actor=_actor()
    customer,company,member=_context(membership,actor)
    record=_folder(folder,customer,company,member)
    start=drafts._validate(policy.offset,start)
    rows=frappe.get_all(admin.RECEIPT,filters={"customer":customer.name,"company_scope":company.name,
        "membership":member.name,"folder":record.name,"submitted_by":actor},
        fields=["name","filename","byte_count","submitted_at"],order_by="creation desc, name asc",
        limit_start=start,limit_page_length=PAGE+1)
    return {"items":[{"receipt":r.name,"filename":r.filename,"size":r.byte_count,
        "submitted_at":str(r.submitted_at),"status":"Received"} for r in rows[:PAGE]],
        "next":start+PAGE if len(rows)>PAGE else None}

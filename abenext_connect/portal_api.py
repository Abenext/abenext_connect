"""Customer portal endpoints. All remain denied until central licensing exists.

Session identity, exact membership, explicit folder and grant scope enforced
independently of the entitlement check. No administrator draft APIs exposed.
"""
import frappe
from . import customer_api as c
from . import entitlements
from .licensing_v2 import guard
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


def _context(membership,actor,write=False):
    member=c._get(c.MEMBER,membership)
    company=c._get(c.COMPANY,member.company_scope)
    customer=c._get(c.CUSTOMER,company.customer)
    if not policy.member_allowed(actor,customer.as_dict(),company.as_dict(),member.as_dict(),c._user_enabled(actor)):
        frappe.throw("Customer portal access denied.",frappe.PermissionError)
    if write:guard.require_scope("connect.portal",customer.name,company.name)
    return customer,company,member


def _folder(folder,customer,company,member,upload=False):
    record=c._get(admin.FOLDER,folder)
    if not policy.folder_allowed(record.as_dict(),customer.as_dict(),company.as_dict(),member.as_dict(),upload=upload):
        frappe.throw("Folder access denied.",frappe.PermissionError)
    return record


def _upload_ready(customer):
    from .intelligence import portal_intake
    return guard.allowed("connect.portal") and guard.allowed("connect.documents") and portal_intake.ready(customer.name)


@frappe.whitelist(methods=["GET"])
def access_status():
    actor=_actor()
    # Only the signed-in user receives a generic readiness explanation.
    return {"available":True,"message":"Authorized saved records remain available; new submissions require an active or grace licence.","upload_available":guard.allowed("connect.portal") and guard.allowed("connect.documents")}


@frappe.whitelist(methods=["GET"])
def companies(start=0):
    actor=_actor()
    start=drafts._validate(policy.offset,start)
    # Until the central contract exists, do not enumerate membership data.
    # Membership ACL remains mandatory even in read-only mode.
    rows=frappe.get_all(c.MEMBER,filters={"member":actor,"enabled":1},fields=["name"],
        order_by="name asc",limit_start=start,limit_page_length=PAGE+1)
    result=[]
    for row in rows[:PAGE]:
        try:
            customer,company,member=_context(row.name,actor)
        except frappe.PermissionError:
            continue
        result.append({"membership":member.name,"customer":customer.customer_name,"company":company.company_name})
    return {"items":result,"next":start+PAGE if len(rows)>PAGE and start+PAGE<=10000 else None}


@frappe.whitelist(methods=["GET"])
def folders(membership):
    actor=_actor()
    customer,company,member=_context(membership,actor)
    rows=frappe.get_all(admin.FOLDER,filters={"membership":member.name,"customer":customer.name,
        "company_scope":company.name,"enabled":1},fields=["name","folder_name","allow_upload","portal_category"],
        order_by="folder_name asc,name asc",limit_page_length=100)
    upload_ready=_upload_ready(customer)
    return [{"name":"","folder_name":"Shared documents","allow_upload":False,"category":"General"}]+[
        {"name":row.name,"folder_name":row.folder_name,"category":row.portal_category or "General","allow_upload":bool(row.allow_upload and upload_ready)}
        for row in rows]


@frappe.whitelist(methods=["GET"])
def dashboard(membership):
    """Bounded member-only overview, with the same grant checks as downloads."""
    actor=_actor()
    customer,company,member=_context(membership,actor)
    scope={"membership":member.name,"customer":customer.name,"company_scope":company.name}
    folder_rows=frappe.get_all(admin.FOLDER,filters={**scope,"enabled":1},
        fields=["name","folder_name","portal_category"],order_by="folder_name asc,name asc",limit_page_length=101)
    allowed={r.name:r for r in folder_rows[:100]}
    revision=str(frappe.db.get_value(probe.DOCTYPE,company.configuration,"modified"))
    grants=frappe.get_all(c.GRANT,filters={**scope,"enabled":1,"configuration_revision":revision},
        fields=["name","folder"],order_by="creation desc,name desc",limit_page_length=101)
    recent=[]
    shared=0
    by_folder={"":{"folder":"","name":"Shared documents","category":"General","count":0}}
    by_folder.update({key:{"folder":key,"name":row.folder_name,"category":row.portal_category or "General","count":0} for key,row in allowed.items()})
    by_status={}
    for row in grants[:100]:
        if row.folder and row.folder not in allowed:
            continue
        try:
            doc=c.permitted_original(row.name,actor)
        except frappe.PermissionError:
            continue
        if doc.get("library_recycled_at"):
            continue
        shared+=1
        by_folder[row.folder or ""]["count"]+=1
        status=doc.review_status or "Unknown"
        by_status[status]=by_status.get(status,0)+1
        if len(recent)<5:
            recent.append({"grant":row.name,"filename":doc.original_name,"media_type":doc.media_type,
                "folder_name":allowed[row.folder].folder_name if row.folder else "Shared documents",
                "status":doc.review_status})
    from .intelligence import portal_intake
    rows=frappe.get_all(portal_intake.DOCTYPE,filters={**scope,"configuration":company.configuration,
        "configuration_revision":revision,"submitted_by":actor},
        fields=["folder","filename","status","submitted_at"],order_by="creation desc,name desc",limit_page_length=26)
    submissions=[{"folder":r.folder,"filename":r.filename,"folder_name":allowed[r.folder].folder_name,
        "status":r.status,"submitted_at":str(r.submitted_at)} for r in rows[:25] if r.folder in allowed]
    _context(membership,actor)
    return {"customer":customer.customer_name,"company":company.company_name,
        "folders":len(allowed)+1,"shared":shared,"recent":recent,"submissions":submissions[:5],
        "branding":admin._branding_view(customer),"folder_stats":list(by_folder.values()),"status_counts":by_status,
        "limited":len(folder_rows)>100 or len(grants)>100 or len(rows)>25}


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
        if doc.get("library_recycled_at"):
            continue
        output.append({"grant":row.name,"filename":doc.original_name,"document_type":doc.document_type,
                       "size":doc.byte_count,"media_type":doc.media_type,"status":doc.review_status})
    return {"items":output,"next":start+PAGE if len(rows)>PAGE and start+PAGE<=10000 else None}


@frappe.whitelist(methods=["GET"])
def download(grant):
    actor=_actor()
    row=c._get(c.GRANT,grant)
    customer,company,member=_context(row.membership,actor)
    if row.folder:
        _folder(row.folder,customer,company,member)
    doc=c.permitted_original(row.name,actor)
    if doc.get("library_recycled_at"):
        frappe.throw("Document access denied.",frappe.PermissionError)
    return drafts._original_response(doc)


@frappe.whitelist(methods=["POST"])
def upload(membership,folder,filename,content_base64,confirmation):
    actor=_actor()
    if confirmation!="AUTHORIZED_CUSTOMER_DOCUMENT":
        frappe.throw("Confirm authorization to submit this document.",frappe.ValidationError)
    with probe._lock():
        customer,company,member=_context(membership,actor,write=True)
        record=_folder(folder,customer,company,member,upload=True)
        entitlements.require_scoped("connect.documents",customer.name,company.name)
        if not _upload_ready(customer):
            frappe.throw("Customer uploads are not activated; isolated malware screening is required.",frappe.PermissionError)
        from .intelligence import portal_intake
        return drafts._validate(portal_intake.submit,customer,company,member,record,actor,filename,content_base64)


@frappe.whitelist(methods=["GET"])
def intake_status(membership,folder):
    actor=_actor()
    customer,company,member=_context(membership,actor)
    record=_folder(folder,customer,company,member)
    from .intelligence import portal_intake
    revision=str(frappe.db.get_value(probe.DOCTYPE,company.configuration,"modified"))
    rows=frappe.get_all(portal_intake.DOCTYPE,filters={"customer":customer.name,"company_scope":company.name,
        "membership":member.name,"folder":record.name,"submitted_by":actor,"configuration":company.configuration,
        "configuration_revision":revision},fields=["name","filename","status","submitted_at"],
        order_by="creation desc",limit_page_length=25)
    return [{"receipt":r.name,"filename":r.filename,"status":r.status,"submitted_at":str(r.submitted_at)} for r in rows]


@frappe.whitelist(methods=["GET"])
def submissions(membership,folder,start=0):
    actor=_actor()
    customer,company,member=_context(membership,actor)
    record=_folder(folder,customer,company,member)
    start=drafts._validate(policy.offset,start)
    revision=str(frappe.db.get_value(probe.DOCTYPE,company.configuration,"modified"))
    rows=frappe.get_all(admin.RECEIPT,filters={"customer":customer.name,"company_scope":company.name,
        "membership":member.name,"folder":record.name,"submitted_by":actor,"configuration_revision":revision},
        fields=["name","filename","byte_count","submitted_at"],order_by="creation desc, name asc",
        limit_start=start,limit_page_length=PAGE+1)
    return {"items":[{"receipt":r.name,"filename":r.filename,"size":r.byte_count,
        "submitted_at":str(r.submitted_at),"status":"Received"} for r in rows[:PAGE]],
        "next":start+PAGE if len(rows)>PAGE and start+PAGE<=10000 else None}


@frappe.whitelist(methods=["GET"])
def submission_history(membership,folder,start=0):
    """All intake states, paginated within the current authorized revision."""
    actor=_actor()
    customer,company,member=_context(membership,actor)
    record=_folder(folder,customer,company,member)
    start=drafts._validate(policy.offset,start)
    from .intelligence import portal_intake
    revision=str(frappe.db.get_value(probe.DOCTYPE,company.configuration,"modified"))
    rows=frappe.get_all(portal_intake.DOCTYPE,filters={"customer":customer.name,"company_scope":company.name,
        "membership":member.name,"folder":record.name,"submitted_by":actor,"configuration":company.configuration,
        "configuration_revision":revision},fields=["name","filename","byte_count","status","submitted_at"],
        order_by="creation desc,name desc",limit_start=start,limit_page_length=PAGE+1)
    return {"items":[{"receipt":r.name,"filename":r.filename,"size":r.byte_count,
        "status":r.status,"submitted_at":str(r.submitted_at)} for r in rows[:PAGE]],
        "next":start+PAGE if len(rows)>PAGE and start+PAGE<=10000 else None}


@frappe.whitelist(methods=["GET"])
def activity(membership):
    """Current member's request notifications and bounded record activity; no delivery or read receipts."""
    actor=_actor()
    customer,company,member=_context(membership,actor)
    scope=admin._request_scope(customer,company,member)
    folders=frappe.get_all(admin.FOLDER,filters={"customer":customer.name,"company_scope":company.name,"membership":member.name,"enabled":1},
        fields=["name","folder_name","allow_upload"],order_by="folder_name asc,name asc",limit_page_length=101)
    allowed={r.name:r for r in folders[:100]}
    request_filters={**scope,"folder":["in",list(allowed)]}
    requests=[]
    if allowed:
        rows=frappe.get_all(admin.REQUEST,filters=request_filters,fields=["name","folder","request_title","status","requested_at","closed_at","due_date"],
            order_by="modified desc,name desc",limit_page_length=26)
        open_rows=frappe.get_all(admin.REQUEST,filters={**request_filters,"status":"Open"},fields=["name","folder","request_title","status","requested_at","closed_at","due_date"],
            order_by="creation desc,name desc",limit_page_length=26)
        upload_ready=_upload_ready(customer)
        for r in open_rows[:25]:
            requests.append({"title":r.request_title,"folder":r.folder,"folder_name":allowed[r.folder].folder_name,
                "status":r.status,"at":str(r.requested_at),"due_date":str(r.due_date or ""),
                "overdue":policy.overdue(r.status,r.due_date,frappe.utils.nowdate()),"can_upload":bool(allowed[r.folder].allow_upload and upload_ready)})
    else:
        rows=[];open_rows=[]
    events=[{"title":r.request_title,"kind":"Document request","status":r.status,"at":str(r.closed_at or r.requested_at),
        "folder":r.folder,"folder_name":allowed[r.folder].folder_name} for r in rows[:25]]
    from .intelligence import portal_intake
    intake=[]
    if allowed:
        intake_scope=dict(scope);intake_scope["submitted_by"]=intake_scope.pop("recipient")
        intake=frappe.get_all(portal_intake.DOCTYPE,filters={**intake_scope,"folder":["in",list(allowed)]},
            fields=["filename","folder","status","submitted_at","finished_at"],order_by="modified desc,name desc",limit_page_length=26)
    for r in intake[:25]:
        events.append({"title":r.filename,"kind":"Submission","status":r.status,"at":str(r.finished_at or r.submitted_at),
            "folder":r.folder,"folder_name":allowed[r.folder].folder_name})
    events.sort(key=lambda r:r["at"],reverse=True)
    _context(membership,actor)
    return {"requests":requests,"activity":events[:25],"limited":len(folders)>100 or len(open_rows)>25 or len(rows)>25 or len(intake)>25 or len(events)>25}

"""Explicit per-membership logical portal folders and grant placement."""
import frappe
from . import customer_api as c
from . import portal_policy as policy
from .finance import desktop_probe as probe
from .intelligence import draft_api as drafts

FOLDER="Abenext Connect Portal Folder"
RECEIPT="Abenext Connect Portal Submission"


def _context(membership):
    member=c._active(c._get(c.MEMBER,membership))
    company=c._active(c._get(c.COMPANY,member.company_scope))
    customer=c._active(c._get(c.CUSTOMER,company.customer))
    if not policy.member_allowed(member.member,customer.as_dict(),company.as_dict(),member.as_dict(),c._user_enabled(member.member)):
        frappe.throw("Membership scope invalid.",frappe.PermissionError)
    return customer,company,member


@frappe.whitelist(methods=["POST"])
def save_folder(membership,folder_name,allow_upload=False,enabled=True):
    probe._admin()
    if type(allow_upload) is not bool or type(enabled) is not bool:
        frappe.throw("Invalid folder settings.",frappe.ValidationError)
    title=drafts._validate(policy.folder_name,folder_name)
    with probe._lock():
        customer,company,member=_context(membership)
        name=c.rules.key("portal-folder",member.name,title.casefold())
        values={"customer":customer.name,"company_scope":company.name,"membership":member.name,
            "folder_name":title,"allow_upload":int(allow_upload),"enabled":int(enabled),
            "changed_by":frappe.session.user,"changed_at":frappe.utils.now_datetime()}
        if frappe.db.exists(FOLDER,name):
            frappe.db.set_value(FOLDER,name,values)
        else:
            c._insert(FOLDER,name,values)
        frappe.db.commit()
    return {"name":name,"folder_name":title,"enabled":enabled,"allow_upload":allow_upload}


@frappe.whitelist(methods=["GET"])
def folders(membership):
    probe._admin()
    customer,company,member=_context(membership)
    return frappe.get_all(FOLDER,filters={"membership":member.name,"customer":customer.name,"company_scope":company.name},
        fields=["name","folder_name","enabled","allow_upload"],order_by="folder_name asc",limit_page_length=100)


@frappe.whitelist(methods=["POST"])
def place_grant(grant,folder=None):
    probe._admin()
    with probe._lock():
        row=c._active(c._get(c.GRANT,grant))
        customer,company,member=_context(row.membership)
        if row.customer!=customer.name or row.company_scope!=company.name:
            frappe.throw("Document scope differs.",frappe.PermissionError)
        if folder:
            record=c._get(FOLDER,folder)
            if not policy.folder_allowed(record.as_dict(),customer.as_dict(),company.as_dict(),member.as_dict()):
                frappe.throw("Folder belongs to a different membership.",frappe.PermissionError)
        c.permitted_original(row.name,member.member)
        frappe.db.set_value(c.GRANT,row.name,"folder",folder or "")
        frappe.db.commit()
    return {"placed":True}


REQUEST="Abenext Connect Portal Request"
PAGE=25


def _request_scope(customer,company,member):
    return {"customer":customer.name,"company_scope":company.name,"membership":member.name,
        "configuration":company.configuration,"configuration_revision":str(frappe.db.get_value(probe.DOCTYPE,company.configuration,"modified")),
        "recipient":member.member}


def _request_rows(scope,start=0):
    rows=frappe.get_all(REQUEST,filters=scope,fields=["name","folder","request_title","status","requested_at","closed_at"],
        order_by="creation desc,name desc",limit_start=start,limit_page_length=PAGE+1)
    return {"items":[{"name":r.name,"folder":r.folder,"title":r.request_title,"status":r.status,
        "requested_at":str(r.requested_at),"closed_at":str(r.closed_at) if r.closed_at else ""} for r in rows[:PAGE]],
        "next":start+PAGE if len(rows)>PAGE and start+PAGE<=10000 else None}


@frappe.whitelist(methods=["POST"])
def create_request(membership,folder,title,confirmation):
    probe._admin()
    if confirmation!="ASSIGN_PORTAL_DOCUMENT_REQUEST":
        frappe.throw("Confirm document request assignment.",frappe.ValidationError)
    title=drafts._validate(policy.request_title,title)
    with probe._lock():
        customer,company,member=_context(membership)
        record=c._get(FOLDER,folder)
        if not policy.folder_allowed(record.as_dict(),customer.as_dict(),company.as_dict(),member.as_dict(),upload=True):
            frappe.throw("Choose an enabled upload folder for this member.",frappe.PermissionError)
        scope=_request_scope(customer,company,member)
        name=c.rules.key("portal-request",member.name,record.name,scope["configuration_revision"],title.casefold())
        if frappe.db.exists(REQUEST,name):
            existing=c._get(REQUEST,name)
            if any(existing.get(k)!=v for k,v in scope.items()) or existing.folder!=record.name:
                frappe.throw("Request scope differs.",frappe.PermissionError)
            return {"name":name,"status":existing.status,"duplicate":True}
        if frappe.db.count(REQUEST,{**scope,"status":"Open"})>=100:
            frappe.throw("Open request limit reached for this member.",frappe.ValidationError)
        c._insert(REQUEST,name,{**scope,"folder":record.name,"request_title":title,"status":"Open",
            "requested_by":frappe.session.user,"requested_at":frappe.utils.now_datetime()})
        frappe.db.commit()
        return {"name":name,"status":"Open","duplicate":False}


@frappe.whitelist(methods=["GET"])
def requests(membership,start=0):
    probe._admin()
    customer,company,member=_context(membership)
    return _request_rows(_request_scope(customer,company,member),drafts._validate(policy.offset,start))


@frappe.whitelist(methods=["POST"])
def close_request(membership,request,status,confirmation):
    probe._admin()
    if confirmation!="CLOSE_PORTAL_DOCUMENT_REQUEST":
        frappe.throw("Confirm document request status.",frappe.ValidationError)
    with probe._lock():
        customer,company,member=_context(membership)
        scope=_request_scope(customer,company,member)
        row=c._get(REQUEST,request)
        if any(row.get(k)!=v for k,v in scope.items()):
            frappe.throw("Request scope differs.",frappe.PermissionError)
        status=drafts._validate(policy.request_transition,row.status,status)
        frappe.db.set_value(REQUEST,row.name,{"status":status,"closed_by":frappe.session.user,"closed_at":frappe.utils.now_datetime()})
        frappe.db.commit()
    return {"name":row.name,"status":status}


@frappe.whitelist(methods=["GET"])
def monitor_submissions(membership,start=0,status="All"):
    probe._admin()
    customer,company,member=_context(membership)
    start=drafts._validate(policy.offset,start)
    if status not in ("All",)+policy.INTAKE_STATES:
        frappe.throw("Invalid submission status.",frappe.ValidationError)
    from .intelligence import portal_intake
    scope=_request_scope(customer,company,member)
    scope["submitted_by"]=scope.pop("recipient")
    filters=dict(scope)
    if status!="All":filters["status"]=status
    rows=frappe.get_all(portal_intake.DOCTYPE,filters=filters,fields=["name","filename","folder","status","byte_count","submitted_at","finished_at"],
        order_by="creation desc,name desc",limit_start=start,limit_page_length=PAGE+1)
    return {"counts":{state:frappe.db.count(portal_intake.DOCTYPE,{**scope,"status":state}) for state in policy.INTAKE_STATES},
        "items":[{"name":r.name,"filename":r.filename,"folder":r.folder,"status":r.status,"size":r.byte_count,
        "submitted_at":str(r.submitted_at),"finished_at":str(r.finished_at) if r.finished_at else ""} for r in rows[:PAGE]],
        "next":start+PAGE if len(rows)>PAGE and start+PAGE<=10000 else None}

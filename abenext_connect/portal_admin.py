"""Explicit per-membership logical portal folders and grant placement."""
import frappe
from .licensing_v2 import guard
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
def save_folder(membership,folder_name,allow_upload=False,enabled=True,category=None):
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
        if category is not None:
            values["portal_category"]=drafts._validate(policy.category,category)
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
        fields=["name","folder_name","enabled","allow_upload","portal_category"],order_by="folder_name asc",limit_page_length=100)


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
    rows=frappe.get_all(REQUEST,filters=scope,fields=["name","folder","request_title","status","requested_at","closed_at","due_date"],
        order_by="creation desc,name desc",limit_start=start,limit_page_length=PAGE+1)
    return {"items":[{"name":r.name,"folder":r.folder,"title":r.request_title,"status":r.status,
        "requested_at":str(r.requested_at),"closed_at":str(r.closed_at) if r.closed_at else "",
        "due_date":str(r.due_date or ""),"overdue":policy.overdue(r.status,r.due_date,frappe.utils.nowdate())} for r in rows[:PAGE]],
        "next":start+PAGE if len(rows)>PAGE and start+PAGE<=10000 else None}


@frappe.whitelist(methods=["POST"])
def create_request(membership,folder,title,confirmation,due_date=""):
    probe._admin()
    if confirmation!="ASSIGN_PORTAL_DOCUMENT_REQUEST":
        frappe.throw("Confirm document request assignment.",frappe.ValidationError)
    title=drafts._validate(policy.request_title,title)
    due_date=drafts._validate(policy.due_date,due_date)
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
            "requested_by":frappe.session.user,"requested_at":frappe.utils.now_datetime(),"due_date":due_date or None})
        _audit(scope,name,"Request assigned",due_date or "")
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
        _audit(scope,row.name,"Request "+status.lower(),"")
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


AUDIT="Abenext Connect Portal Audit"


def _audit(scope,request,action,detail):
    import secrets
    name=c.rules.key("portal-audit",request,secrets.token_hex(16))
    c._insert(AUDIT,name,{**scope,"request":request,"action":action,"detail":detail,
        "actor":frappe.session.user,"event_at":frappe.utils.now_datetime()})


def _open_request(membership,request):
    customer,company,member=_context(membership)
    scope=_request_scope(customer,company,member)
    row=c._get(REQUEST,request)
    if any(row.get(k)!=v for k,v in scope.items()) or row.status!="Open":
        frappe.throw("Open request scope differs.",frappe.PermissionError)
    folder=c._get(FOLDER,row.folder)
    if not policy.folder_allowed(folder.as_dict(),customer.as_dict(),company.as_dict(),member.as_dict(),upload=True):
        frappe.throw("Request folder is not available.",frappe.PermissionError)
    return scope,row


@frappe.whitelist(methods=["POST"])
def set_due_date(membership,request,due_date,confirmation):
    probe._admin()
    if confirmation!="UPDATE_PORTAL_REQUEST_DUE_DATE":
        frappe.throw("Confirm due date change.",frappe.ValidationError)
    due=drafts._validate(policy.due_date,due_date)
    with probe._lock():
        scope,row=_open_request(membership,request)
        before=str(row.due_date or "")
        if before!=due:
            frappe.db.set_value(REQUEST,row.name,"due_date",due or None)
            _audit(scope,row.name,"Due date changed",(before or "None")+" -> "+(due or "None"))
            frappe.db.commit()
    return {"due_date":due}


@frappe.whitelist(methods=["POST"])
def prepare_reminder(membership,request,channel,confirmation):
    probe._admin()
    if confirmation!="PREPARE_PORTAL_REMINDER_ONLY":
        frappe.throw("Confirm reminder preparation only.",frappe.ValidationError)
    with probe._lock():
        scope,row=_open_request(membership,request)
        body=drafts._validate(policy.reminder_text,row.request_title,str(row.due_date or ""),channel)
        # No recipient address inferred, provider call, dispatch, or delivery claim.
        _audit(scope,row.name,channel+" reminder prepared","Draft only; not sent")
        frappe.db.commit()
    return {"subject":"Abenext Connect document request","body":body,"channel":channel,"sent":False}


@frappe.whitelist(methods=["GET"])
def audit(membership,start=0):
    probe._admin()
    customer,company,member=_context(membership)
    scope=_request_scope(customer,company,member)
    start=drafts._validate(policy.offset,start)
    rows=frappe.get_all(AUDIT,filters=scope,fields=["request","action","detail","actor","event_at"],
        order_by="creation desc,name desc",limit_start=start,limit_page_length=PAGE+1)
    return {"items":[{"request":r.request,"action":r.action,"detail":r.detail,"actor":r.actor,"at":str(r.event_at)} for r in rows[:PAGE]],
        "next":start+PAGE if len(rows)>PAGE and start+PAGE<=10000 else None}


@frappe.whitelist(methods=["GET"])
def submission_report(customer,company_scope,status="All",format="preview"):
    probe._admin()
    owner=c._active(c._get(c.CUSTOMER,customer))
    company=c._active(c._get(c.COMPANY,company_scope))
    if company.customer!=owner.name:
        frappe.throw("Company does not belong to selected customer.",frappe.PermissionError)
    if status not in ("All",)+policy.INTAKE_STATES or format not in ("preview","csv","xlsx"):
        frappe.throw("Invalid report filters.",frappe.ValidationError)
    from .intelligence import portal_intake
    scope={"customer":owner.name,"company_scope":company.name,"configuration":company.configuration,
        "configuration_revision":str(frappe.db.get_value(probe.DOCTYPE,company.configuration,"modified"))}
    if status!="All":scope["status"]=status
    rows=frappe.get_all(portal_intake.DOCTYPE,filters=scope,
        fields=["filename","submitted_by","status","byte_count","submitted_at","finished_at"],order_by="creation desc,name desc",limit_page_length=1001)
    data=[[r.filename,r.submitted_by,r.status,r.byte_count,str(r.submitted_at),str(r.finished_at or "")] for r in rows[:1000]]
    if format=="preview":
        return {"customer":owner.customer_name,"company":company.company_name,"count":len(data),"limited":len(rows)>1000,"items":data[:25]}
    if len(rows)>1000:
        frappe.throw("Report exceeds 1000 records. Narrow the status filter before exporting.",frappe.ValidationError)
    header=["Customer","Company","Document","Submitted by","Status","Bytes","Submitted at","Finished at"]
    table=[header]+[[policy.export_cell(v) for v in [owner.customer_name,company.company_name,*r]] for r in data]
    from werkzeug.wrappers import Response
    if format=="csv":
        import csv
        from io import StringIO
        output=StringIO(newline="")
        csv.writer(output).writerows(table)
        raw=output.getvalue().encode("utf-8-sig");mime="text/csv; charset=utf-8"
    else:
        from frappe.utils.xlsxutils import make_xlsx
        raw=make_xlsx(table,"Submissions").getvalue();mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(raw,content_type=mime,headers={"Content-Disposition":'attachment; filename="portal-submissions.'+format+'"',
        "Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})


def _branding_view(customer):
    return {"title":customer.get("portal_title") or "Documents & accounting",
        "welcome":customer.get("portal_welcome") or "Access documents shared with your assigned company.",
        "accent":customer.get("portal_accent") or "Abenext"}


@frappe.whitelist(methods=["GET"])
def branding_settings(customer):
    probe._admin()
    return _branding_view(c._active(c._get(c.CUSTOMER,customer)))


@frappe.whitelist(methods=["POST"])
def save_branding(customer,title,welcome,accent,confirmation):
    probe._admin()
    if confirmation!="SAVE_CUSTOMER_PORTAL_BRANDING":
        frappe.throw("Confirm customer branding settings.",frappe.ValidationError)
    values=drafts._validate(policy.branding,title,welcome,accent)
    with probe._lock():
        owner=c._active(c._get(c.CUSTOMER,customer))
        frappe.db.set_value(c.CUSTOMER,owner.name,values)
        frappe.db.commit()
    return _branding_view(c._get(c.CUSTOMER,customer))


@frappe.whitelist(methods=["GET"])
def onboarding(membership):
    probe._admin()
    customer,company,member=_context(membership)
    from . import entitlements
    from .intelligence import portal_intake
    scope={"customer":customer.name,"company_scope":company.name,"membership":member.name,"enabled":1}
    folder_count=frappe.db.count(FOLDER,scope)
    upload_count=frappe.db.count(FOLDER,{**scope,"allow_upload":1})
    portal_ready=guard.scoped_available("connect.portal",customer.name,company.name)
    documents_ready=guard.scoped_available("connect.documents",customer.name,company.name)
    return {"steps":[{"label":"Customer and company assigned","ready":True},{"label":"Existing enabled user assigned","ready":True},
        {"label":"At least one member folder","ready":folder_count>0},{"label":"Upload folder configured","ready":upload_count>0},
        {"label":"Private storage and screening readiness flags","ready":portal_intake.ready(customer.name)},
        {"label":"Portal entitlement","ready":bool(portal_ready)},{"label":"Document entitlement","ready":bool(documents_ready)}],
        "folders":folder_count,"upload_folders":upload_count,"portal_access_verified":False}


@frappe.whitelist(methods=["GET"])
def welcome_invitation(membership):
    probe._admin()
    customer,company,member=_context(membership)
    return {"subject":"Welcome to Abenext Connect","body":drafts._validate(policy.welcome_draft,customer.customer_name,company.company_name),
        "sent":False,"account_created":False}

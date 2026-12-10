"""Administrator-managed production onboarding records.

Existing diagnostic integrations remain administrator-only. These records do
not grant commercial features, alter existing credentials, or expose a tenant.
A configuration can be assigned to one customer permanently; moving an
existing data-bearing configuration across customers is deliberately forbidden.
"""
import frappe
from frappe.utils import now_datetime
from . import customer_scope as rules
from .finance import desktop_probe as probe
from .intelligence import draft_api as drafts
from .intelligence import approval_api as approvals

CUSTOMER="Abenext Connect Customer"
COMPANY="Abenext Connect Company Scope"
MEMBER="Abenext Connect Portal Membership"
GRANT="Abenext Connect Portal Document"


def _get(doctype,name):
    if not probe._valid(name,64):
        frappe.throw("Invalid record identifier.",frappe.ValidationError)
    return frappe.get_doc(doctype,name)


def _active(doc):
    if not doc.enabled:
        frappe.throw("Record is disabled.",frappe.PermissionError)
    return doc


def _stamp():
    return {"assigned_by":frappe.session.user,"assigned_at":now_datetime()}


def _user_enabled(user):
    return isinstance(user,str) and user not in ("Guest","Administrator","") and bool(frappe.db.get_value("User",user,"enabled"))


def _insert(doctype,name,values):
    return frappe.get_doc({"doctype":doctype,"name":name,**values}).insert(ignore_permissions=True,set_name=name)


@frappe.whitelist(methods=["POST"])
def create_customer(customer_name, customer_code, mobile_number=None):
    probe._admin()
    customer_name=drafts._validate(rules.label,customer_name)
    customer_code=drafts._validate(rules.code,customer_code)
    mobile_number=drafts._validate(rules.mobile_number,mobile_number)
    name=rules.key("customer",customer_code)
    with probe._lock():
        if frappe.db.exists(CUSTOMER,name):
            frappe.throw("Customer code already exists.",frappe.ValidationError)
        _insert(CUSTOMER,name,{"customer_name":customer_name,"customer_code":customer_code,"mobile_number":mobile_number,"enabled":1,
                "registered_by":frappe.session.user,"registered_at":now_datetime()})
        frappe.db.commit()
    return {"name":name,"customer_name":customer_name,"customer_code":customer_code,"mobile_number":mobile_number}


@frappe.whitelist(methods=["POST"])
def set_customer_mobile(customer,mobile_number,expected_modified,confirmation=None):
    probe._admin()
    if confirmation!="SAVE_CUSTOMER_MOBILE":
        frappe.throw("Confirm the customer mobile update.")
    value=drafts._validate(rules.mobile_number,mobile_number)
    with probe._lock():
        owner=_active(_get(CUSTOMER,customer))
        current=frappe.db.get_value(CUSTOMER,owner.name,["modified","enabled"],as_dict=True,for_update=True)
        if not current or not current.enabled or str(current.modified)!=str(expected_modified):
            return {"saved":False,"reason":"Customer changed. Reload before saving."}
        frappe.db.set_value(CUSTOMER,owner.name,"mobile_number",value)
        frappe.db.commit()
        return {"saved":True,"mobile_number":value,"modified":str(frappe.db.get_value(CUSTOMER,owner.name,"modified"))}


@frappe.whitelist(methods=["GET"])
def customers():
    probe._admin()
    return frappe.get_all(CUSTOMER,fields=["name","customer_name","customer_code","enabled","server_customer_id"],
                          order_by="customer_name asc",limit_page_length=100)


@frappe.whitelist(methods=["GET"])
def customer_list(search="",start=0,page_size=25,status="All",sort="name_asc",code=""):
    """Paginated customer directory, restricted to the existing administrator role."""
    probe._admin()
    if not isinstance(search,str) or len(search)>140 or status not in ("All","Active","Disabled"):
        frappe.throw("Invalid customer filter.",frappe.ValidationError)
    try:
        start=int(start);page_size=int(page_size)
    except (TypeError,ValueError):
        frappe.throw("Invalid pagination.",frappe.ValidationError)
    if start<0 or page_size not in (25,50,100):
        frappe.throw("Invalid pagination.",frappe.ValidationError)
    orders={"name_asc":"customer_name ASC, name ASC","name_desc":"customer_name DESC, name ASC","code_asc":"customer_code ASC, name ASC","code_desc":"customer_code DESC, name ASC","updated_desc":"modified DESC, name ASC","updated_asc":"modified ASC, name ASC"}
    if not isinstance(sort,str) or sort not in orders or not isinstance(code,str) or len(code)>140:
        frappe.throw("Invalid customer sort or code filter.",frappe.ValidationError)
    # Static SQL with bound parameters; LOCATE treats wildcard characters literally.
    conditions=[];params={}
    if status!="All":
        conditions.append("enabled = %(enabled)s")
        params["enabled"]=1 if status=="Active" else 0
    search=search.strip()
    if search:
        conditions.append("(LOCATE(%(search)s, LOWER(customer_name)) > 0 OR LOCATE(%(search)s, LOWER(customer_code)) > 0)")
        params["search"]=search.lower()
    if code.strip():
        conditions.append("LOCATE(%(code)s, LOWER(customer_code)) > 0")
        params["code"]=code.strip().lower()
    where=" WHERE "+" AND ".join(conditions) if conditions else ""
    total=frappe.db.sql("SELECT COUNT(*) FROM `tabAbenext Connect Customer`"+where,params)[0][0]
    rows=frappe.db.sql("SELECT name, customer_name, customer_code, mobile_number, enabled, modified FROM `tabAbenext Connect Customer`"+where+
        " ORDER BY "+orders[sort]+" LIMIT %(page_size)s OFFSET %(start)s",
        {**params,"page_size":page_size,"start":start},as_dict=True)
    return {"rows":rows,"total":total,"start":start,"page_size":page_size}


def _customer_delete_blocker(owner):
    """Never cascade or allow reuse of an identity with existing business data."""
    if owner.server_customer_id:
        return "Customer is linked to the Central Server."
    if frappe.db.exists(COMPANY, {"customer": owner.name}):
        return "Customer has assigned companies. Linked business data must be preserved."
    return _linked_record_blocker(CUSTOMER, owner.name, {"customer", "storage_customer"})


def _linked_record_blocker(doctype, name, fieldnames):
    """Conservative reference check, including legacy Data-based ownership fields."""
    for row in frappe.get_all("DocType", filters={"module": "Abenext Connect"},
                              fields=["name", "issingle"]):
        if row.name == doctype:
            continue
        meta = frappe.get_meta(row.name)
        for field in meta.fields:
            if not ((field.fieldname in fieldnames and field.fieldtype in ("Data", "Link"))
                    or (field.fieldtype == "Link" and field.options == doctype)):
                continue
            if row.issingle:
                linked = frappe.db.get_single_value(row.name, field.fieldname) == name
            else:
                linked = frappe.db.exists(row.name, {field.fieldname: name})
            if linked:
                return "Linked records must be retained: " + row.name + "."
    return None


@frappe.whitelist(methods=["POST"])
def delete_customer(customer, expected_modified, confirmation):
    probe._admin()
    if confirmation != "DELETE_UNUSED_CONNECT_CUSTOMER":
        frappe.throw("Confirm deletion of this exact unused customer.", frappe.ValidationError)
    with probe._lock():
        owner = _get(CUSTOMER, customer)
        if not isinstance(expected_modified, str) or expected_modified != str(owner.modified):
            return {"deleted": False, "reason": "Customer changed. Refresh the list and try again."}
        reason = _customer_delete_blocker(owner)
        if reason:
            return {"deleted": False, "reason": reason}
        # Keep Frappe's standard link and dynamic-link validation enabled.
        frappe.delete_doc(CUSTOMER, owner.name, ignore_permissions=True)
        frappe.db.commit()
    return {"deleted": True}


@frappe.whitelist(methods=["POST"])
def bind_company(customer,configuration,company_name,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_EXISTING_COMPANY_OWNERSHIP":
        frappe.throw("Confirm ownership of existing configuration and every associated document.",frappe.ValidationError)
    company_name=drafts._validate(rules.label,company_name)
    with probe._lock():
        owner=_active(_get(CUSTOMER,customer))
        cfg=drafts._config(configuration)
        name=rules.key("company",cfg.name)
        if frappe.db.exists(COMPANY,name):
            existing=_get(COMPANY,name)
            if existing.customer!=owner.name:
                frappe.throw("Configuration already belongs to another customer; transfer is forbidden.",frappe.PermissionError)
            return {"name":existing.name,"company_name":existing.company_name}
        _insert(COMPANY,name,{"customer":owner.name,"configuration":cfg.name,"company_name":company_name,
                "enabled":1,"registered_by":frappe.session.user,"registered_at":now_datetime()})
        frappe.db.commit()
    return {"name":name,"company_name":company_name}


@frappe.whitelist(methods=["GET"])
def companies(customer):
    probe._admin()
    owner=_get(CUSTOMER,customer)
    return frappe.get_all(COMPANY,filters={"customer":owner.name},
                        fields=["name","customer","configuration","company_name","enabled"],
                        order_by="company_name asc",limit_page_length=100)


@frappe.whitelist(methods=["POST"])
def add_member(company_scope, member):
    probe._admin()
    if not _user_enabled(member):
        frappe.throw("Select an existing enabled user other than Administrator or Guest.",frappe.ValidationError)
    with probe._lock():
        company=_active(_get(COMPANY,company_scope))
        _active(_get(CUSTOMER,company.customer))
        name=rules.key("membership",company.name,member)
        if frappe.db.exists(MEMBER,name):
            old=_get(MEMBER,name)
            if not old.enabled:
                # Re-enabling membership must not revive old file grants.
                frappe.db.set_value(MEMBER,name,{"enabled":1,**_stamp()})
        else:
            _insert(MEMBER,name,{"customer":company.customer,"company_scope":company.name,
                    "member":member,"enabled":1,**_stamp()})
        frappe.db.commit()
    return {"name":name,"member":member}


@frappe.whitelist(methods=["GET"])
def members(company_scope):
    probe._admin()
    company=_get(COMPANY,company_scope)
    return frappe.get_all(MEMBER,filters={"company_scope":company.name,"customer":company.customer},
                          fields=["name","member","enabled"],order_by="member asc",limit_page_length=100)


@frappe.whitelist(methods=["POST"])
def revoke_member(membership):
    probe._admin()
    with probe._lock():
        row=_get(MEMBER,membership)
        frappe.db.set_value(MEMBER,row.name,"enabled",0)
        # Revoke every document grant even if a membership is later restored.
        frappe.db.sql("UPDATE `tabAbenext Connect Portal Document` SET enabled=0 WHERE membership=%s",(row.name,))
        frappe.db.sql("UPDATE `tabAbenext Connect Portal Folder` SET enabled=0, allow_upload=0 WHERE membership=%s",(row.name,))
        frappe.db.commit()
    return {"enabled":False}


@frappe.whitelist(methods=["GET"])
def eligible_documents(membership):
    probe._admin()
    row=_active(_get(MEMBER,membership))
    company=_active(_get(COMPANY,row.company_scope))
    _active(_get(CUSTOMER,company.customer))
    revision=str(frappe.db.get_value(probe.DOCTYPE,company.configuration,"modified"))
    return frappe.get_all(drafts.DOCTYPE,filters={"configuration":company.configuration,
        "configuration_revision":revision,"review_status":"Approved for review"},
        fields=["name","original_name","document_type","content_digest"],
        order_by="modified desc",limit_page_length=100)


@frappe.whitelist(methods=["POST"])
def grant_document(membership,draft,confirmation):
    probe._admin()
    if confirmation!="EXPLICIT_CUSTOMER_DOCUMENT_SHARE":
        frappe.throw("Confirm this exact original may be shared with the selected user.",frappe.ValidationError)
    with probe._lock():
        member=_active(_get(MEMBER,membership))
        company=_active(_get(COMPANY,member.company_scope))
        _active(_get(CUSTOMER,company.customer))
        doc=drafts._doc(draft)
        if (member.customer!=company.customer or not _user_enabled(member.member)
                or doc.configuration!=company.configuration or doc.review_status!="Approved for review"
                or not approvals._current(doc.configuration,doc.configuration_revision)):
            frappe.throw("Document and recipient must belong to the same current company.",frappe.PermissionError)
        name=rules.key("grant",member.name,doc.name)
        values={"customer":company.customer,"company_scope":company.name,"membership":member.name,
                "draft":doc.name,"configuration_revision":doc.configuration_revision,
                "source_digest":doc.content_digest,"enabled":1,**_stamp()}
        if frappe.db.exists(GRANT,name):
            frappe.db.set_value(GRANT,name,values)
        else:
            _insert(GRANT,name,values)
        frappe.db.commit()
    return {"name":name,"enabled":True,"portal_live":False}


@frappe.whitelist(methods=["GET"])
def grants(membership):
    probe._admin()
    row=_get(MEMBER,membership)
    return frappe.get_all(GRANT,filters={"membership":row.name,"company_scope":row.company_scope,
        "customer":row.customer},fields=["name","draft","enabled","assigned_at"],order_by="creation desc",limit_page_length=100)


@frappe.whitelist(methods=["POST"])
def revoke_document(grant):
    probe._admin()
    with probe._lock():
        row=_get(GRANT,grant)
        frappe.db.set_value(GRANT,row.name,"enabled",0)
        frappe.db.commit()
    return {"enabled":False}


def permitted_original(grant,actor):
    # Actor is always derived from authenticated session by public caller.
    row=_get(GRANT,grant)
    member=_get(MEMBER,row.membership)
    company=_get(COMPANY,row.company_scope)
    customer=_get(CUSTOMER,row.customer)
    draft=frappe.get_doc(drafts.DOCTYPE,row.draft)
    revision=str(frappe.db.get_value(probe.DOCTYPE,company.configuration,"modified"))
    if not rules.allows_document(actor,customer.as_dict(),company.as_dict(),member.as_dict(),
            row.as_dict(),draft.as_dict(),revision,_user_enabled(actor)):
        frappe.throw("Document access denied.",frappe.PermissionError)
    return draft

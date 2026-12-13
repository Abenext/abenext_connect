import frappe
from . import service,client


def _admin():
    if frappe.session.user!="Administrator":
        frappe.throw("Administrator required.",frappe.PermissionError)


@frappe.whitelist(methods=["GET"])
def status():
    _admin()
    return service.public_status()


@frappe.whitelist(methods=["POST"])
def activate(activation_code):
    _admin()
    try:return service.activate(activation_code)
    except Exception:
        frappe.db.rollback()
        frappe.throw("Activation failed. Check the code or contact Abenext; do not blindly reuse a spent code.",frappe.ValidationError)


@frappe.whitelist(methods=["POST"])
def refresh():
    _admin()
    try:return service.refresh()
    except Exception:
        frappe.db.rollback()
        frappe.throw("Licence refresh unavailable; last verified entitlement retained.",frappe.ValidationError)

@frappe.whitelist(methods=["GET"])
def mode():
    if frappe.session.user=="Guest":
        frappe.throw("Sign in required.",frappe.PermissionError)
    from .guard import READ_POSTS
    s,_=service.state()
    return {"state":s.state,"reason":s.reason,"renew_reminder":s.renew_reminder,"read_posts":sorted(READ_POSTS)}


@frappe.whitelist(methods=["GET"])
def settlement_status():
    """Redacted local operation counts; no provider requests or raw tokens."""
    _admin()
    from . import usage
    doc=service.row()
    if not doc or not doc.licence_id:return {"counts":{},"pending":[]}
    scope={"licence_id":doc.licence_id,"installation_id":doc.installation_id}
    states=("Requested","Reserved","Started","Settlement pending","Held","Settled","Released")
    counts={state:frappe.db.count(usage.DOCTYPE,{**scope,"state":state}) for state in states}
    rows=frappe.get_all(usage.DOCTYPE,filters={**scope,"state":["in",["Started","Settlement pending","Held"]]},
        fields=["operation_id","state","outcome","modified"],order_by="modified desc",limit_page_length=50)
    return {"counts":counts,"pending":[{"operation_id":r.operation_id,"state":r.state,
        "outcome":r.outcome or "","modified":str(r.modified)} for r in rows]}


@frappe.whitelist(methods=["GET"])
def scope_provisioning(company_scope):
    """Read-only administrator handover. No scope registration or licence grant."""
    _admin()
    from abenext_connect import customer_api as c
    from .reference import scope_digest
    company=c._active(c._get(c.COMPANY,company_scope))
    c._active(c._get(c.CUSTOMER,company.customer))
    doc=service.row()
    if not doc:frappe.throw("Licence installation record required.",frappe.ValidationError)
    return {"product":client.PRODUCT,"site_domain":service.domain(),
            "installation_id":doc.installation_id,
            "scope_digest":scope_digest("company",company.name),
            "central_approval_required":True}

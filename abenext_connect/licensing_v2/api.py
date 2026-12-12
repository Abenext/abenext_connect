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

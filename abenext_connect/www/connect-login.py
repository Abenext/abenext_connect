import frappe
from frappe.sessions import get_csrf_token
from abenext_connect.login_policy import target

no_cache=1

def get_context(context):
    context.no_cache=1
    context.next_route=target(frappe.form_dict.get("next"))
    context.is_guest=frappe.session.user=="Guest"
    context.is_admin=frappe.session.user=="Administrator"
    context.user_id=frappe.session.user
    context.csrf_token=get_csrf_token() or ""
    return context

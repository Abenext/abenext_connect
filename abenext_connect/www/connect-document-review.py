import frappe
from frappe.sessions import get_csrf_token
from abenext_connect.api import foundation_access

no_cache = 1


def get_context(context):
    context.no_cache = 1
    context.allowed = foundation_access(frappe.session.user)
    if context.allowed:
        context.csrf_token = get_csrf_token()
    return context

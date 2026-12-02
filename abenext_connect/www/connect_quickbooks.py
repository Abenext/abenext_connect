import frappe
from frappe.sessions import get_csrf_token

from abenext_connect.api import foundation_access
from abenext_connect.finance.configuration import PROVIDERS, FREQUENCIES

no_cache = 1


def get_context(context):
    context.no_cache = 1
    context.allowed = foundation_access(frappe.session.user)
    if context.allowed:
        context.csrf_token = get_csrf_token()
        context.providers = PROVIDERS
        context.frequencies = FREQUENCIES
    return context

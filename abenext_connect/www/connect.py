import frappe

from abenext_connect.api import foundation_access
from abenext_connect.catalog import feature_catalog

no_cache = 1


def get_context(context):
    context.no_cache = 1
    context.allowed = foundation_access(frappe.session.user)
    context.is_guest = frappe.session.user == "Guest"
    context.modules = feature_catalog() if context.allowed else []
    context.setup_inventory = []
    if context.allowed:
        from abenext_connect.live_setup import inventory
        context.setup_inventory = inventory()
    return context

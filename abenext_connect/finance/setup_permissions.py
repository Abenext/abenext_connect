"""Keep development setup records inaccessible to non-Administrator users."""
import frappe

from abenext_connect.api import foundation_access


def query_conditions(user=None):
    return "" if foundation_access(user or frappe.session.user) else "1=0"


def has_permission(doc, user=None, permission_type=None, **kwargs):
    if not foundation_access(user or frappe.session.user):
        return False
    return None

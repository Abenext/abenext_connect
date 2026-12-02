"""Customer portal data boundary, blocked by central entitlement until approved.

Do not use existing Administrator draft APIs as portal APIs.
"""
import frappe
from . import customer_api as customers
from . import entitlements
from .intelligence import draft_api as drafts


@frappe.whitelist(methods=["GET"])
def documents():
    actor=frappe.session.user
    if actor in ("Guest","Administrator") or not customers._user_enabled(actor):
        frappe.throw("Customer portal access denied.",frappe.PermissionError)
    # Current central contract is unavailable. Do not grant access locally.
    entitlements.require_feature("connect.portal")
    memberships=frappe.get_all(customers.MEMBER,filters={"member":actor,"enabled":1},
                              fields=["name"],limit_page_length=100)
    if not memberships:
        return []
    grants=frappe.get_all(customers.GRANT,filters={"membership":["in",[m.name for m in memberships]],"enabled":1},
                          fields=["name"],limit_page_length=100)
    output=[]
    for row in grants:
        try:
            doc=customers.permitted_original(row.name,actor)
        except frappe.PermissionError:
            continue
        output.append({"grant":row.name,"filename":doc.original_name,"document_type":doc.document_type,
                       "size":doc.byte_count,"status":doc.review_status})
    return output


@frappe.whitelist(methods=["GET"])
def download(grant):
    actor=frappe.session.user
    if actor in ("Guest","Administrator") or not customers._user_enabled(actor):
        frappe.throw("Customer portal access denied.",frappe.PermissionError)
    entitlements.require_feature("connect.portal")
    return drafts._original_response(customers.permitted_original(grant,actor))

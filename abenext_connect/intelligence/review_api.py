"""Administrator-only diagnostic for sample text; no file upload or posting."""
import frappe
from abenext_connect.api import foundation_access
from .review import review_text


@frappe.whitelist(methods=["POST"])
def classify_sample(text):
    if not foundation_access(frappe.session.user):
        frappe.throw("Administrator access required.", frappe.PermissionError)
    try:
        return review_text(text)
    except ValueError as exc:
        frappe.throw(str(exc), frappe.ValidationError)

"""Administrator-only development setup; never stores credentials or contacts providers."""
import frappe

from abenext_connect.api import foundation_access
from .configuration import FIELDS, normalize, readiness

DOCTYPE = "Abenext Connect QB Configuration"


def _guard():
    if not foundation_access(frappe.session.user):
        frappe.throw("QuickBooks setup is restricted to the site Administrator.", frappe.PermissionError)


def _validate(values):
    try:
        return normalize(values)
    except ValueError as exc:
        frappe.throw(str(exc), frappe.ValidationError)


def _view(doc):
    return {**{k: doc.get(k) for k in FIELDS}, "name": doc.name,
            "modified": str(doc.modified), "connection_verified": False}


@frappe.whitelist(methods=["GET"])
def list_configurations():
    _guard()
    return frappe.get_list(DOCTYPE, fields=["name", "business_name", "provider", "company_hint"],
                           order_by="business_name asc, name asc", limit_page_length=100)


@frappe.whitelist(methods=["GET"])
def get_configuration(name):
    _guard()
    doc = frappe.get_doc(DOCTYPE, name)
    doc.check_permission("read")
    return _view(doc)


@frappe.whitelist(methods=["POST"])
def save_configuration(values, name=None, modified=None):
    _guard()
    if isinstance(values, str):
        try:
            values = frappe.parse_json(values)
        except (TypeError, ValueError):
            frappe.throw("Invalid configuration.", frappe.ValidationError)
    values = _validate(values)
    if name:
        doc = frappe.get_doc(DOCTYPE, name)
        doc.check_permission("write")
        if str(doc.modified) != modified:
            frappe.throw("Configuration changed. Reload it before saving.", frappe.TimestampMismatchError)
        doc.update(values)
        doc.save()
    else:
        doc = frappe.get_doc({"doctype": DOCTYPE, **values})
        doc.insert()
    return _view(doc)


@frappe.whitelist(methods=["GET"])
def check_configuration(name):
    _guard()
    doc = frappe.get_doc(DOCTYPE, name)
    doc.check_permission("read")
    return readiness({k: doc.get(k) for k in FIELDS})

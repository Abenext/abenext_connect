import frappe

from . import __version__
from .catalog import PRODUCT, feature_catalog


def foundation_access(user):
    return user == "Administrator"


@frappe.whitelist(methods=["GET"])
def overview():
    if not foundation_access(frappe.session.user):
        frappe.throw("Connect foundation is restricted to Administrator.", frappe.PermissionError)
    return {
        "product": PRODUCT,
        "version": __version__,
        "milestone": "C1",
        "licensing": "Not connected",
        "modules": feature_catalog(),
    }

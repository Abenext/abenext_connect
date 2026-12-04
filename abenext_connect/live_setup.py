"""Live site setup inventory, not provider verification or authorization."""
import frappe
from .api import foundation_access

SETUP = (
    ("Customers", "Abenext Connect Customer", {}, "/connect-customers"),
    ("Company scopes", "Abenext Connect Company Scope", {}, "/connect-customers"),
    ("QuickBooks configurations", "Abenext Connect QB Configuration", {}, "/connect-quickbooks"),
    ("QuickBooks Online connections", "Abenext Connect Online Connection", {}, "/connect-online"),
    ("ShareFile configurations", "Abenext Connect ShareFile Configuration", {}, "/connect-sharefile"),
    ("Twilio WhatsApp channels", "Abenext Connect Channel", {"provider": "Twilio WhatsApp"}, "/connect-communications"),
    ("WhatsApp webhook settings", "Abenext Connect Webhook Setting", {}, "/connect-communications"),
    ("WhatsApp media settings", "Abenext Connect Media Setting", {}, "/connect-communications"),
    ("WhatsApp bots", "Abenext Connect WhatsApp Bot", {}, "/connect-communications"),
)

def inventory():
    if not foundation_access(frappe.session.user):
        frappe.throw("Administrator access required.", frappe.PermissionError)
    rows = []
    for label, doctype, filters, route in SETUP:
        count = frappe.db.count(doctype, filters) if frappe.db.exists("DocType", doctype) else None
        rows.append({"label": label, "count": count, "route": route,
                     "status": "Schema missing" if count is None else
                     "Setup required" if not count else "Records saved; verification separate"})
    return rows

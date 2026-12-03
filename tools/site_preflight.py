"""Run inside an initialized Frappe bench console; never writes to the site."""
import json

def collect():
    import frappe
    if not frappe.has_permission("DocType", "read") or frappe.session.user != "Administrator":
        raise PermissionError("Administrator required")
    apps = sorted(frappe.get_installed_apps())
    fields = ["name", "module", "custom", "istable", "issingle"]
    doctypes = frappe.get_all("DocType", fields=fields, order_by="name asc")
    modules = frappe.get_all("Module Def", fields=["name", "app_name"], order_by="name asc")
    roles = frappe.get_all("Role", pluck="name", order_by="name asc")
    return {"installed_apps": apps, "doctypes": doctypes, "modules": modules, "roles": roles}

def main():
    print(json.dumps(collect(), indent=2, default=str))

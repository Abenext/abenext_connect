"""Administrator-only setup evidence; not an entitlement or production readiness gate."""
import time
import frappe
from .api import foundation_access

CUSTOMER = "Abenext Connect Customer"
CONFIG = "Abenext Connect QB Configuration"
COMPANY = "Abenext Connect Company Scope"
SNAPSHOT = "Abenext Connect QB Snapshot"
SCHEDULE = "Abenext Connect QB Test Schedule"

def _steps(customer, cfg, binding, snapshot, schedule, mappings, sharefile, channels, bots, online):
    steps = []
    def add(title, route, state, detail):
        steps.append({"title": title, "route": route, "state": state, "detail": detail})
    add("Customer registration", "/connect-customers", "done" if customer else "pending",
        "Active customer saved." if customer else "Register an active customer.")
    add("Company configuration & assignment", "/connect-customers" if cfg else "/connect-quickbooks",
        "done" if binding and customer else "pending",
        "Company assigned to this customer." if binding and customer else "Save and assign the QuickBooks company to this customer.")
    provider = cfg.provider if cfg else "QuickBooks"
    read_ok = bool(snapshot or online)
    add("QuickBooks connection", "/connect-online" if provider == "Online" else "/connect-quickbooks",
        "done" if read_ok else "running" if schedule == "Reading" else "pending",
        "Verified read snapshot saved." if snapshot else "Online company verified; environment and current access require separate checks." if online else "Verify the selected company through a provider connection.")
    add("Scheduled master data read", "/connect-quickbooks" if provider != "Online" else "/connect-online",
        "done" if schedule == "Snapshot saved" else "running" if schedule == "Reading" else "error" if schedule == "Read failed or closed" else "pending",
        "Scheduled test snapshot saved; temporary authorization only." if schedule == "Snapshot saved" else "Scheduled read running." if schedule == "Reading" else "Scheduled read failed or closed." if schedule == "Read failed or closed" else "Verify an automatic read run; permanent synchronization is separate.")
    add("Master synchronization", "/connect-master-sync", "pending",
        str(mappings) + " local mappings saved; full synchronization not verified.")
    add("Invoice & Bill posting", "/connect-document-review", "pending",
        "Independent approval and live posting readback required.")
    add("ShareFile integration", "/connect-sharefile", "pending",
        "Folder connection recorded; live file exchange still requires verification." if sharefile else "Connect the company folder and verify file exchange.")
    add("WhatsApp & Email", "/connect-communications#channels", "pending",
        str(channels) + " channels saved; actual message delivery verification required.")
    add("WhatsApp Bot", "/connect-communications#bot", "pending",
        str(bots) + " bot configurations saved; live conversation verification required.")
    add("Licensing", "/connect", "pending", "On hold until functional acceptance and Central Server authorization.")
    return steps

@frappe.whitelist(methods=["GET"])
def status(customer=None, configuration=None):
    if not foundation_access(frappe.session.user):
        frappe.throw("Administrator access required.", frappe.PermissionError)
    customers = frappe.get_all(CUSTOMER, filters={"enabled": 1}, fields=["name", "customer_name"], order_by="customer_name asc", limit_page_length=100)
    configs = frappe.get_all(CONFIG, fields=["name", "business_name", "provider", "modified"], order_by="business_name asc", limit_page_length=100)
    if customer and not any(row.name == customer for row in customers):
        frappe.throw("Unknown active customer.", frappe.ValidationError)
    if not customer and len(customers) == 1:
        customer = customers[0].name
    bindings = frappe.get_all(COMPANY, fields=["name", "customer", "configuration", "enabled"], limit_page_length=500)
    bound = {r.configuration: r for r in bindings}
    options = [r for r in configs if r.name not in bound or bound[r.name].customer == customer]
    if configuration and not any(r.name == configuration for r in options):
        frappe.throw("Configuration is outside the selected customer scope.", frappe.PermissionError)
    if not configuration and len(options) == 1:
        configuration = options[0].name
    cfg = next((r for r in options if r.name == configuration), None)
    binding = bound.get(configuration) if cfg else None
    if binding and (binding.customer != customer or not binding.enabled):
        binding = None
    snap = online = sharefile = False
    schedule = ""
    mappings = channels = bots = 0
    if cfg:
        revision = str(cfg.modified)
        if cfg.provider == "Desktop":
            snap = bool(frappe.db.exists(SNAPSHOT, {"configuration": cfg.name, "configuration_modified": revision}))
            row = frappe.db.get_value(SCHEDULE, "desktop-read-test", ["configuration", "config_revision", "enabled", "expires_epoch", "run_status", "last_snapshot"], as_dict=True)
            if row and row.configuration == cfg.name and row.config_revision == revision and row.enabled:
                try:
                    active = float(row.expires_epoch) > time.time()
                except (TypeError, ValueError):
                    active = False
                if active:
                    schedule = row.run_status
                    if schedule == "Snapshot saved" and not (row.last_snapshot and frappe.db.exists(SNAPSHOT, {"name": row.last_snapshot, "configuration": cfg.name, "configuration_modified": revision})):
                        schedule = ""
        elif cfg.provider == "Online":
            online = bool(frappe.db.exists("Abenext Connect Online Connection", {"configuration": cfg.name, "configuration_revision": revision, "authorized": 1, "connection_status": "Company verified"}))
        sharefile = bool(frappe.db.exists("Abenext Connect ShareFile Configuration", {"configuration": cfg.name, "configuration_revision": revision, "authorized": 1, "test_status": "Mapped folder verified"}))
        if binding:
            scope = {"company_scope": binding.name, "configuration": cfg.name, "configuration_revision": revision}
            mappings = frappe.db.count("Abenext Connect Master Mapping", scope)
            channels = frappe.db.count("Abenext Connect Channel", scope)
            bots = frappe.db.count("Abenext Connect WhatsApp Bot", scope)
    steps = _steps(customer, cfg, binding, snap, schedule, mappings, sharefile, channels, bots, online)
    return {"customers": [{"name": r.name, "label": r.customer_name} for r in customers],
            "configurations": [{"name": r.name, "label": r.business_name + " · " + r.provider} for r in options],
            "customer": customer or "", "configuration": configuration or "", "steps": steps}

"""Saved non-secret Desktop preferences; never grants or resumes a read session."""
import frappe
from . import desktop_probe as probe, master_preview as preview
from abenext_connect.customer_scope import key

DOCTYPE = "Abenext Connect Desktop Preference"
MODES = ("preview", "snapshot", "transaction_check")


def normalize(company_file, test_mode):
    if test_mode not in MODES:
        raise ValueError("Select a supported test mode.")
    return preview.canonical_file(company_file), test_mode


def _configuration(configuration):
    probe._admin()
    doc = frappe.get_doc(probe.DOCTYPE, configuration)
    doc.check_permission("read")
    if doc.provider != "Desktop":
        frappe.throw("Choose a Desktop configuration.", frappe.ValidationError)
    return doc


def _view(cfg):
    revision = str(cfg.modified)
    row = frappe.db.get_value(DOCTYPE, key("desktop-preference", cfg.name),
        ["configuration", "configuration_revision", "company_file", "test_mode"], as_dict=True)
    if row and row.configuration == cfg.name and row.configuration_revision == revision:
        path, mode = normalize(row.company_file, row.test_mode)
        return {"company_file":path,"test_mode":mode,"source":"Saved preferences"}
    # Recover the exact existing registration or last scheduled test file;
    # never infer another company's file or carry across configuration edits.
    for table, filters, label in (
        ("Abenext Connect Desktop Registration", {"configuration":cfg.name,"configuration_revision":revision}, "Saved registration"),
        ("Abenext Connect QB Test Schedule", {"configuration":cfg.name,"config_revision":revision}, "Saved scheduled test"),
    ):
        path = frappe.db.get_value(table, filters, "company_file")
        if path:
            return {"company_file":preview.canonical_file(path),"test_mode":"preview","source":label}
    return {"company_file":"","test_mode":"preview","source":"Not saved"}


@frappe.whitelist(methods=["GET"])
def load(configuration):
    return _view(_configuration(configuration))


@frappe.whitelist(methods=["POST"])
def save(configuration, expected_modified, company_file, test_mode):
    probe._admin()
    try:
        path, mode = normalize(company_file, test_mode)
    except ValueError as exc:
        frappe.throw(str(exc), frappe.ValidationError)
    with probe._lock():
        cfg = _configuration(configuration)
        cfg.check_permission("write")
        if str(cfg.modified) != expected_modified:
            frappe.throw("Configuration changed. Reload before saving.", frappe.TimestampMismatchError)
        name = key("desktop-preference",cfg.name)
        values = {"configuration":cfg.name,"configuration_revision":str(cfg.modified),
                  "company_file":path,"test_mode":mode}
        if frappe.db.exists(DOCTYPE,name):
            frappe.db.set_value(DOCTYPE,name,values)
        else:
            frappe.get_doc({"doctype":DOCTYPE,"name":name,**values}).insert(ignore_permissions=True,set_name=name)
        frappe.db.commit()
        return _view(cfg)

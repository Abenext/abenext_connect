"""Read-only bench execute check; no hooks, migration or activation."""
import importlib.util
import json
import re
from pathlib import Path

def report():
    import frappe
    from . import __version__
    from .entitlements import FEATURE_IDS,UnconfiguredEntitlements
    root=Path(__file__).resolve().parent
    schemas=[]
    missing=[]
    missing_fields=[]
    for path in sorted((root/"abenext_connect/doctype").glob("*/*.json")):
        row=json.loads(path.read_text());name=row["name"];schemas.append(name)
        if not frappe.db.exists("DocType",name):
            missing.append(name);continue
        meta=frappe.get_meta(name)
        for field in row.get("fields",[]):
            if not meta.has_field(field["fieldname"]):missing_fields.append(name+"."+field["fieldname"])
    flags=set()
    for path in root.rglob("*.py"):
        if path.name=="install_preflight.py":continue
        flags.update(re.findall(r'["\\x27](abenext_connect_[a-z0-9_]+_verified)["\\x27]',path.read_text()))
    enabled=sorted(key for key in flags if frappe.conf.get(key))
    dependencies={module:importlib.util.find_spec(module) is not None for module in ("requests","jwt","twilio","werkzeug","cryptography","jsonschema","referencing")}
    return {"app_version":__version__,"installed":"abenext_connect" in frappe.get_installed_apps(),
        "doc_types":len(schemas),"missing_doc_types":missing,"missing_metadata_fields":missing_fields,
        "optional_runtime_imports":dependencies,"verification_flags_set":enabled,
        "central_default_denies":all(not UnconfiguredEntitlements().allows(feature) for feature in FEATURE_IDS),
        "production_ready":False,"note":"Read-only metadata check, not database columns, provider tests, scanner or browser acceptance."}

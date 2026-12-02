"""Internal Online master snapshot reader; never reinterpret Desktop identities."""
import hashlib
import json
import frappe
from . import online_api as online
from . import online_protocol as q
from . import desktop_probe as probe


def load(doc,name):
    cfg,company,owner=online._context(doc.configuration)
    connection=online._doc(cfg,company,owner)
    if not connection.authorized or str(cfg.modified)!=doc.configuration_revision or not probe._valid(name,64):
        raise ValueError("Current authorized Online company snapshot required")
    row=frappe.get_doc(online.SNAPSHOT,name)
    if (row.configuration!=cfg.name or row.customer!=owner.name or row.company_scope!=company.name
            or row.configuration_revision!=doc.configuration_revision or row.environment!=connection.environment
            or row.realm_id!=connection.realm_id):
        raise ValueError("Online snapshot scope differs")
    data=json.loads(row.rows_json)
    if not isinstance(data,list) or len(data)>q.MAX_ROWS or hashlib.sha256(q.canonical(data)).hexdigest()!=row.content_digest:
        raise ValueError("Online snapshot integrity failed")
    return row,data

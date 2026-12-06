"""Private library search, recent files and append-only review history."""
import hashlib
import json
import secrets

import frappe

from abenext_connect.finance import desktop_probe as probe
from . import draft_api as drafts, library_api as library, folder_api as folders

DOCTYPE = "Abenext Connect Document History"
FIELDS = ["name", "original_name", "library_name", "library_folder", "document_type",
          "review_status", "ocr_status", "modified", "byte_count"]
MAX_RECENT = 30
MAX_RESULTS = 50


def record(doc, event, detail="", payload=None, revision=None):
    """Internal only. Caller owns the surrounding transaction."""
    rev = int(doc.review_revision or 0) if revision is None else revision
    key = (hashlib.sha256(("review-version\0"+doc.name+"\0"+str(rev)).encode()).hexdigest()
           if event == "Review version" else secrets.token_hex(32))
    if event == "Review version" and frappe.db.exists(DOCTYPE, key):
        return
    frappe.get_doc({"doctype": DOCTYPE, "name": key, "configuration": doc.configuration,
                    "draft": doc.name, "event": event, "actor": frappe.session.user,
                    "revision": rev, "detail": detail[:500],
                    "review_payload": payload or ""}).insert(ignore_permissions=True, set_name=key)


def _scoped(configuration, name):
    cfg = drafts._config(configuration)
    doc = drafts._doc(name)
    if doc.configuration != cfg.name:
        frappe.throw("Document belongs to another company.", frappe.PermissionError)
    return cfg, doc


@frappe.whitelist(methods=["POST"])
def remember(configuration, name):
    cfg, doc = _scoped(configuration, name)
    with probe._lock():
        # Recheck active document under the same site lock.
        _, doc = _scoped(configuration, name)
        key, _ = library._preference(cfg)
        raw = frappe.db.get_value(library.PREFERENCE, key, "recent_json") if frappe.db.exists(library.PREFERENCE,key) else None
        values = [doc.name]+[n for n in json.loads(raw or "[]") if n != doc.name]
        recent = json.dumps(values[:MAX_RECENT])
        if frappe.db.exists(library.PREFERENCE,key):
            frappe.db.set_value(library.PREFERENCE,key,"recent_json",recent)
        else:
            frappe.get_doc({"doctype":library.PREFERENCE,"name":key,"configuration":cfg.name,
                            "library_user":frappe.session.user,"favorites_json":"[]",
                            "recent_json":recent}).insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
    return {"saved":True}


@frappe.whitelist(methods=["GET"])
def recent(configuration):
    cfg = drafts._config(configuration)
    key, _ = library._preference(cfg)
    raw = frappe.db.get_value(library.PREFERENCE,key,"recent_json") if frappe.db.exists(library.PREFERENCE,key) else None
    names = json.loads(raw or "[]")[:MAX_RECENT]
    if not names:
        return []
    rows = frappe.get_all(drafts.DOCTYPE, filters={"configuration":cfg.name,
                          "name":["in",names],"library_recycled_at":["is","not set"]},
                          fields=FIELDS,limit_page_length=MAX_RECENT)
    by_name = {r.name:r for r in rows}
    return [by_name[n] for n in names if n in by_name]


@frappe.whitelist(methods=["GET"])
def search(configuration, query="", status="", document_type=""):
    cfg = drafts._config(configuration)
    if not isinstance(query,str) or len(query)>140 or any(ord(c)<32 for c in query):
        frappe.throw("Invalid search.",frappe.ValidationError)
    if status not in ("","Draft","Ready for review","Pending Approval","Approved for review","Rejected"):
        frappe.throw("Invalid review status.",frappe.ValidationError)
    if document_type and document_type not in drafts.catalog():
        frappe.throw("Invalid document type.",frappe.ValidationError)
    filters={"configuration":cfg.name,"library_recycled_at":["is","not set"]}
    if status:
        filters["review_status"]=status
    if document_type:
        filters["document_type"]=document_type
    args={}
    query=query.strip()
    if query:
        # Frappe parameterizes LIKE. Reject wildcard characters rather than
        # silently interpreting them as a broader search.
        if any(c in query for c in "%_\\"):
            frappe.throw("Search without wildcard characters.",frappe.ValidationError)
        args["or_filters"]=[["original_name","like","%"+query+"%"],
                            ["library_name","like","%"+query+"%"]]
    rows=frappe.get_all(drafts.DOCTYPE,filters=filters,fields=FIELDS,
                        order_by="modified desc, name asc",limit_page_length=MAX_RESULTS+1,**args)
    return {"items":rows[:MAX_RESULTS],"more":len(rows)>MAX_RESULTS}


@frappe.whitelist(methods=["GET"])
def timeline(configuration, name):
    _, doc = _scoped(configuration,name)
    events=frappe.get_all(DOCTYPE,filters={"configuration":doc.configuration,"draft":doc.name},
                         fields=["name","event","actor","revision","detail","creation"],
                         order_by="creation desc, name desc",limit_page_length=101)
    approvals=frappe.get_all("Abenext Connect Accounting Review",filters={"configuration":doc.configuration,"draft":doc.name},
                fields=["name","draft_revision","status","submitted_by","submitted_at","decided_by","decided_at"],
                order_by="creation desc",limit_page_length=100)
    return {"events":events[:100],"more":len(events)>100,"approvals":approvals,
            "current":{"revision":int(doc.review_revision or 0),"status":doc.review_status,
                       "created":str(doc.creation),"owner":doc.owner,"modified":str(doc.modified),
                       "modified_by":doc.modified_by,"ocr_status":doc.ocr_status}}


@frappe.whitelist(methods=["GET"])
def version(configuration, name, reference):
    _, doc = _scoped(configuration,name)
    if not probe._valid(reference,64):
        frappe.throw("Invalid version reference.",frappe.ValidationError)
    row=frappe.db.get_value(DOCTYPE,{"name":reference,"configuration":doc.configuration,
                            "draft":doc.name,"event":"Review version"},
                            ["revision","review_payload","detail","actor","creation"],as_dict=True)
    if not row:
        frappe.throw("Version not available.",frappe.PermissionError)
    return {"revision":row.revision,"review":json.loads(row.review_payload),
            "detail":row.detail,"actor":row.actor,"creation":str(row.creation)}

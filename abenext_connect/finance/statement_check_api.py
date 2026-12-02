"""Administrator-only comparison against manually supplied register CSV."""
import json
import hashlib
import frappe
from frappe.utils import now_datetime
from . import desktop_probe as probe
from . import statement_reconcile as rec
from abenext_connect.intelligence import draft_api as drafts
from abenext_connect.intelligence import approval_api as approvals
from abenext_connect.intelligence import approval_policy as rules
from abenext_connect.intelligence import draft_policy as policy

DOCTYPE="Abenext Connect Statement Check"


def _summary(doc):
    return rec.statement(json.loads(doc.review_payload))


@frappe.whitelist(methods=["GET"])
def balance(name):
    doc=drafts._doc(name)
    return drafts._validate(_summary,doc)


def _view(doc):
    return {"name":doc.name,"revision":doc.draft_revision,"checked_at":str(doc.checked_at),
            "account_id":doc.account_id,"register_digest":doc.register_digest,
            "result":json.loads(doc.result_json)}


@frappe.whitelist(methods=["POST"])
def check(name, expected_revision, snapshot, account, register_csv, confirmation):
    drafts._guard()
    if confirmation!="AUTHORIZED_REGISTER_COMPARISON":
        frappe.throw("Confirm register belongs to this account and statement currency.",frappe.ValidationError)
    with probe._lock():
        doc=drafts._doc(name)
        drafts._validate(policy.require_revision,int(doc.review_revision or 0),expected_revision)
        if not approvals._current(doc.configuration,doc.configuration_revision):
            frappe.throw("Company configuration changed.",frappe.ValidationError)
        summary=drafts._validate(_summary,doc)
        records=drafts._validate(approvals._snapshot,doc,snapshot)
        if records is None:
            frappe.throw("Select a saved master snapshot.",frappe.ValidationError)
        master=drafts._validate(rules._identity,records,"Account",account)
        expected="Bank" if summary["kind"]=="Bank Statement" else "CreditCard"
        if master.get("account_type")!=expected:
            frappe.throw("Selected account type does not match statement.",frappe.ValidationError)
        register=drafts._validate(rec.parse_register,register_csv,account,summary["currency"])
        result={"balance":{k:v for k,v in summary.items() if k!="movements"},
                "comparison":rec.compare(summary,register),
                "evidence":"User-supplied CSV; not a live provider verification."}
        encoded=json.dumps(result,ensure_ascii=False)
        if len(encoded.encode())>1024*1024:
            frappe.throw("Comparison exceeds diagnostic size limit.",frappe.ValidationError)
        checksum=hashlib.sha256(register_csv.encode()).hexdigest()
        frozen=rules.freeze(json.loads(doc.review_payload),doc.configuration,expected_revision,doc.content_digest,snapshot)
        key=rules.fingerprint(doc.name,frozen,account,checksum)
        if frappe.db.exists(DOCTYPE,key):
            return _view(frappe.get_doc(DOCTYPE,key))
        row=frappe.get_doc({"doctype":DOCTYPE,"name":key,"draft":doc.name,
            "configuration":doc.configuration,"draft_revision":expected_revision,
            "snapshot":snapshot,"account_id":account,"register_digest":checksum,
            "review_digest":frozen,"checked_at":now_datetime(),"checked_by":frappe.session.user,
            "result_json":encoded})
        row.insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
        return _view(row)


@frappe.whitelist(methods=["GET"])
def history(name):
    doc=drafts._doc(name)
    rows=frappe.get_all(DOCTYPE,filters={"draft":doc.name,"configuration":doc.configuration,
        "draft_revision":int(doc.review_revision or 0)},fields=["name","checked_at","account_id"],
        order_by="creation desc",limit_page_length=20)
    return [{"name":r.name,"checked_at":str(r.checked_at),"account_id":r.account_id} for r in rows]


@frappe.whitelist(methods=["GET"])
def open_check(name, check_name):
    doc=drafts._doc(name)
    row=frappe.get_doc(DOCTYPE,check_name)
    if row.draft!=doc.name or row.configuration!=doc.configuration or row.draft_revision!=int(doc.review_revision or 0):
        frappe.throw("Comparison belongs to another draft revision.",frappe.PermissionError)
    return _view(row)

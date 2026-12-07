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


@frappe.whitelist(methods=["POST"])
def preview_balance(name, kind, values, rows):
    """Quality-control arithmetic on current form values; never save or post."""
    drafts._doc(name)
    payload=drafts._validate(policy.normalize_review,kind,values,rows)
    return drafts._validate(rec.statement,payload)


def _view(doc):
    return {"name":doc.name,"revision":doc.draft_revision,"checked_at":str(doc.checked_at),
            "account_id":doc.account_id,"register_digest":doc.register_digest,
            "result":json.loads(doc.result_json)}


def _accounts(doc, snapshot, kind):
    if kind not in rec.KINDS or not snapshot:
        raise ValueError("Select a saved statement master snapshot.")
    cfg = frappe.get_doc(probe.DOCTYPE, doc.configuration)
    if not approvals._current(doc.configuration, doc.configuration_revision):
        raise ValueError("Company configuration changed.")
    expected = "Bank" if kind == "Bank Statement" else "CreditCard"
    if cfg.provider == "Online":
        from . import online_snapshot_access
        snap, records = online_snapshot_access.load(doc, snapshot)
        id_key, type_key = "id", "type"
        scope = {"provider": "Online", "snapshot": snap.name, "snapshot_digest": snap.content_digest,
                 "realm": snap.realm_id, "environment": snap.environment}
    else:
        records = approvals._snapshot(doc, snapshot)
        id_key, type_key = "list_id", "account_type"
        scope = {"provider": "Desktop", "snapshot": snapshot}
    if records is None:
        raise ValueError("Select a saved master snapshot.")
    options = [{"id": row[id_key], "name": row["name"]} for row in records
               if row["kind"] == "Account" and row["active"] is True and row[type_key] == expected]
    if len({row["id"] for row in options}) != len(options):
        raise ValueError("Ambiguous account identity in snapshot.")
    return sorted(options, key=lambda row: (row["name"].casefold(), row["id"])), scope


@frappe.whitelist(methods=["GET"])
def accounts(name, snapshot, kind):
    doc = drafts._doc(name)
    options, scope = drafts._validate(_accounts, doc, snapshot, kind)
    return {"accounts": options, "provider": scope["provider"], "verified_live": False}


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
        options, scope = drafts._validate(_accounts, doc, snapshot, summary["kind"])
        if not any(row["id"] == account for row in options):
            frappe.throw("Select an exact active account matching the statement type.", frappe.ValidationError)
        register = drafts._validate(rec.parse_register, register_csv, account, summary["currency"], scope["provider"])
        counter_accounts={}
        if any(r.get("counter_account") for r in register):
            if scope["provider"]=="Online":
                from . import online_snapshot_access
                _,records=drafts._validate(online_snapshot_access.load,doc,snapshot)
                id_key="id"
            else:
                records=drafts._validate(approvals._snapshot,doc,snapshot)
                id_key="list_id"
            from collections import Counter
            active_accounts=[r for r in records if r["kind"]=="Account" and r["active"] is True]
            counts=Counter(r[id_key] for r in active_accounts)
            counter_accounts={r[id_key]:r["name"] for r in active_accounts if counts[r[id_key]]==1 and r[id_key]!=account}
        result={"balance":{k:v for k,v in summary.items() if k!="movements"},
                "comparison":rec.compare(summary,register,counter_accounts),
                "evidence":"User-supplied CSV; not a live provider verification.", "master_scope":scope}
        encoded=json.dumps(result,ensure_ascii=False)
        if len(encoded.encode())>1024*1024:
            frappe.throw("Comparison exceeds diagnostic size limit.",frappe.ValidationError)
        checksum=hashlib.sha256(register_csv.encode()).hexdigest()
        desktop_snapshot = snapshot if scope["provider"] == "Desktop" else ""
        frozen=rules.freeze(json.loads(doc.review_payload),doc.configuration,expected_revision,doc.content_digest,desktop_snapshot,scope)
        key=rules.fingerprint(doc.name,frozen,account,checksum)
        if frappe.db.exists(DOCTYPE,key):
            return _view(frappe.get_doc(DOCTYPE,key))
        row=frappe.get_doc({"doctype":DOCTYPE,"name":key,"draft":doc.name,
            "configuration":doc.configuration,"draft_revision":expected_revision,
            "snapshot":desktop_snapshot or None,"account_id":account,"register_digest":checksum,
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

@frappe.whitelist(methods=["POST"])
def check_online(name, expected_revision, snapshot, account, confirmation):
    """Compare a bounded subset of existing Online movements, never post."""
    from . import online_api, online_snapshot_access, online_bank_register, online_protocol
    drafts._guard()
    if confirmation != "AUTHORIZED_ONLINE_BANK_COMPARISON":
        frappe.throw("Confirm read-only Online comparison.", frappe.ValidationError)
    with probe._lock():
        doc = drafts._doc(name)
        drafts._validate(policy.require_revision, int(doc.review_revision or 0), expected_revision)
        summary = drafts._validate(_summary, doc)
        cfg, company, owner = online_api._context(doc.configuration)
        connection = online_api._doc(cfg, company, owner)
        snap, records = drafts._validate(online_snapshot_access.load, doc, snapshot)
        matches = [r for r in records if r["kind"]=="Account" and r["active"] is True and r["id"]==account and r["type"]=="Bank"]
        if len(matches)!=1 or summary["kind"]!="Bank Statement":
            frappe.throw("Select an exact active Online Bank account.", frappe.ValidationError)
        bearer = drafts._validate(online_api._access, connection)
        drafts._validate(online_protocol.company_info, connection.environment, connection.realm_id, bearer, cfg.company_hint)
        register = drafts._validate(online_bank_register.register, connection.environment, connection.realm_id, bearer, account, summary)
        if not approvals._current(doc.configuration, doc.configuration_revision):
            frappe.throw("Company configuration changed.", frappe.ValidationError)
        result = {"balance":{k:v for k,v in summary.items() if k!="movements"},
                  "comparison":rec.compare(summary,register),
                  "evidence":"Live Online Purchase and Deposit candidates only; not a complete register. Other transaction types, missing currency and unverified purchase direction excluded.",
                  "online_scope":{"snapshot":snap.name,"snapshot_digest":snap.content_digest,
                                  "realm":connection.realm_id,"environment":connection.environment}}
        encoded = json.dumps(result, ensure_ascii=False)
        if len(encoded.encode())>1024*1024:
            frappe.throw("Comparison exceeds diagnostic size limit.", frappe.ValidationError)
        checksum = rules.fingerprint(result["online_scope"], register)
        frozen = rules.freeze(json.loads(doc.review_payload), doc.configuration, expected_revision, doc.content_digest, "", result["online_scope"])
        key = rules.fingerprint(doc.name, frozen, account, checksum)
        if frappe.db.exists(DOCTYPE,key):
            return _view(frappe.get_doc(DOCTYPE,key))
        row=frappe.get_doc({"doctype":DOCTYPE,"name":key,"draft":doc.name,
            "configuration":doc.configuration,"draft_revision":expected_revision,
            "account_id":account,"register_digest":checksum,"review_digest":frozen,
            "checked_at":now_datetime(),"checked_by":frappe.session.user,"result_json":encoded})
        row.insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
        return _view(row)

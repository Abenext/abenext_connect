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
        from . import online_licensing
        def inspect():
            bearer = drafts._validate(online_api._access, connection)
            drafts._validate(online_protocol.company_info, connection.environment, connection.realm_id, bearer, cfg.company_hint)
            return drafts._validate(online_bank_register.register, connection.environment, connection.realm_id, bearer, account, summary)
        register=online_licensing.lookup(customer=owner.name,company_scope=company.name,
            connection=connection,purpose="bank_comparison",
            details={"draft":doc.name,"revision":expected_revision,"source":doc.content_digest,
                     "snapshot":snap.content_digest,"account":account},invoke=inspect)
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


def desktop_target(name, revision, snapshot, account, cfg, path, *, authorize=False, allow_unbound=False):
    """Scope an authorized comparison to one unchanged saved statement."""
    from . import snapshot_api as snapshots
    from datetime import date
    if not probe._valid(name,64) or not probe._valid(snapshot,64):
        raise ValueError("Select a saved statement and snapshot.")
    if type(revision) is not int:
        raise ValueError("Exact draft revision required.")
    doc=drafts._doc(name) if authorize else frappe.get_doc(drafts.DOCTYPE,name)
    policy.require_revision(int(doc.review_revision or 0),revision)
    if doc.get("library_recycled_at") or doc.configuration!=cfg.name or doc.configuration_revision!=str(cfg.modified) or cfg.provider!="Desktop":
        raise ValueError("Statement belongs to another company or revision.")
    summary=_summary(doc)
    if summary["kind"]!="Bank Statement" or not summary["balanced"]:
        raise ValueError("Save a balanced Bank Statement first.")
    if (date.fromisoformat(summary["period_end"])-date.fromisoformat(summary["period_start"])).days>92:
        raise ValueError("Desktop bank capture supports up to 93 days.")
    records=approvals._snapshot(doc,snapshot)
    matches=[row for row in records if row["kind"]=="Account" and row["active"] is True and row["account_type"]=="Bank" and row["list_id"]==account]
    if len(matches)!=1:
        raise ValueError("Select an exact active bank account.")
    snap=frappe.get_doc(snapshots.DOCTYPE,snapshot)
    if path:
        expected=snapshots._scope({"configuration":cfg.name,"expected_path":path,"expected":cfg.company_hint,"import_state":{"kinds":list(json.loads(snap.counts_json))}})
        if expected!=snap.scope_key:
            raise ValueError("Company file must match the selected master snapshot.")
    elif not (authorize and allow_unbound):
        raise ValueError("Verified company file required.")
    return {"draft":name,"revision":revision,"snapshot":snapshot,"snapshot_digest":snap.content_digest,"scope_key":snap.scope_key,
            "account":account,"currency":summary["currency"],"start":summary["period_start"],"end":summary["period_end"],
            "source_digest":doc.content_digest,"review_digest":rules.fingerprint(json.loads(doc.review_payload))}


def validate_desktop_session(state):
    if state.get("bank_protocol")!=2 or state.get("bank_entities") not in (list(probe.protocol.BANK_MOVEMENTS),list(probe.protocol.BANK_ENTITIES)):
        raise ValueError("Capture protocol changed; start a new comparison.")
    target=state["bank_check"]
    cfg=frappe.get_doc(probe.DOCTYPE,state["configuration"])
    if str(cfg.modified)!=state["configuration_modified"]:
        raise ValueError("Configuration changed.")
    current=desktop_target(target["draft"],target["revision"],target["snapshot"],target["account"],cfg,state["expected_path"])
    if current!=target:
        raise ValueError("Statement or snapshot changed.")
    return current


@frappe.whitelist(methods=["POST"])
def finish_desktop(name, username, confirmation):
    """Persist comparison only after authenticated administrator confirms."""
    drafts._guard()
    if confirmation!="AUTHORIZED_DESKTOP_BANK_COMPARISON":
        frappe.throw("Confirm read-only Desktop comparison.",frappe.ValidationError)
    with probe._lock():
        doc=drafts._doc(name)
        state=probe._read(username)
        if not state or state.get("mode")!="bank_check" or state.get("status")!="Bank check complete" or not state.get("company_verified") or state["bank_check"]["draft"]!=doc.name:
            frappe.throw("Complete the authorized Desktop bank capture first.",frappe.ValidationError)
        target=drafts._validate(validate_desktop_session,state)
        if state.get("bank_index")!=len(state["bank_entities"]):
            frappe.throw("Complete every selected query first.",frappe.ValidationError)
        summary=_summary(doc)
        register=state["bank_rows"]
        scope={k:target[k] for k in ("snapshot","snapshot_digest","account","currency","start","end")}
        scope["provider"]="Desktop"
        scope["transaction_types"]=list(state["bank_entities"])
        from collections import Counter
        records=approvals._snapshot(doc,target["snapshot"])
        active=[r for r in records if r["kind"]=="Account" and r["active"] is True]
        counts=Counter(r["list_id"] for r in active)
        counters={r["list_id"]:r["name"] for r in active if counts[r["list_id"]]==1 and r["list_id"]!=target["account"]}
        result={"balance":{k:v for k,v in summary.items() if k!="movements"},
                "comparison":rec.compare(summary,register,counters,counter_basis="Live Desktop simple two-account candidate; unique reference/date/amount"),
                "evidence":"Live Desktop "+", ".join(scope["transaction_types"])+" candidates only; not a complete register. Missing/different currency, non-unit exchange rates, split journals and nonpositive movements excluded.",
                "desktop_scope":scope,"excluded_currency":state["bank_excluded_currency"],"excluded_zero":state["bank_excluded_zero"]}
        encoded=json.dumps(result,ensure_ascii=False)
        if len(encoded.encode())>1024*1024:
            frappe.throw("Comparison exceeds size limit.",frappe.ValidationError)
        checksum=rules.fingerprint(scope,register,state["bank_excluded_currency"],state["bank_excluded_zero"])
        frozen=rules.freeze(json.loads(doc.review_payload),doc.configuration,target["revision"],doc.content_digest,target["snapshot"],scope)
        key=rules.fingerprint(doc.name,frozen,target["account"],checksum)
        if frappe.db.exists(DOCTYPE,key):
            state["bank_saved"]=True
            probe._write(username,state)
            return _view(frappe.get_doc(DOCTYPE,key))
        row=frappe.get_doc({"doctype":DOCTYPE,"name":key,"draft":doc.name,"configuration":doc.configuration,
            "draft_revision":target["revision"],"snapshot":target["snapshot"],"account_id":target["account"],
            "register_digest":checksum,"review_digest":frozen,"checked_at":now_datetime(),"checked_by":frappe.session.user,
            "result_json":encoded})
        row.insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
        state["bank_saved"]=True
        probe._write(username,state)
        return _view(row)


@frappe.whitelist(methods=["POST"])
def desktop_account_candidates(name, expected_revision, check_name, snapshot, account):
    """Return only exact unambiguous live comparison suggestions for blanks."""
    doc=drafts._doc(name)
    drafts._validate(policy.require_revision,int(doc.review_revision or 0),expected_revision)
    if doc.review_status not in ("Draft","Ready for review","Rejected") or not approvals._current(doc.configuration,doc.configuration_revision):
        frappe.throw("Open an editable current draft.",frappe.ValidationError)
    check=frappe.get_doc(DOCTYPE,check_name)
    if check.draft!=doc.name or check.configuration!=doc.configuration or check.draft_revision!=expected_revision or check.snapshot!=snapshot or check.account_id!=account:
        frappe.throw("Select the same saved comparison, snapshot and account.",frappe.ValidationError)
    result=json.loads(check.result_json)
    scope=result.get("desktop_scope",{})
    if scope.get("provider")!="Desktop" or scope.get("snapshot")!=snapshot or scope.get("account")!=account:
        frappe.throw("Live Desktop comparison evidence required.",frappe.ValidationError)
    payload=json.loads(doc.review_payload)
    if rules.freeze(payload,doc.configuration,expected_revision,doc.content_digest,snapshot,scope)!=check.review_digest:
        frappe.throw("Comparison revision changed.",frappe.ValidationError)
    from . import snapshot_api as snapshots
    snap=frappe.get_doc(snapshots.DOCTYPE,snapshot)
    if scope.get("snapshot_digest")!=snap.content_digest:
        frappe.throw("Snapshot changed.",frappe.ValidationError)
    records=drafts._validate(approvals._snapshot,doc,snapshot)
    from collections import Counter
    active=[r for r in records if r["kind"]=="Account" and r["active"] is True]
    counts=Counter(r["list_id"] for r in active)
    names={r["list_id"]:r["name"] for r in active if counts[r["list_id"]]==1 and r["list_id"]!=account}
    summary=drafts._validate(rec.statement,payload)
    matches=[]
    for row in result["comparison"]["rows"]:
        index=row.get("row",0)-1
        candidate=row.get("counter_account_candidate") or {}
        identity=candidate.get("id")
        if (row.get("status")!="Unique reference candidate" or row.get("candidate_count")!=1
                or not 0<=index<len(payload["rows"]) or payload["rows"][index].get("QuickBooks Account")
                or identity not in names):
            continue
        movement=summary["movements"][index]
        if any(row.get(key)!=movement[key] for key in ("date","reference","description","amount")):
            continue
        matches.append({"row":index,"list_id":identity,"name":names[identity]})
    return {"matches":matches,"posting_enabled":False}

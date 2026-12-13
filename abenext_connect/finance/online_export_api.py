"""Prepare immutable Online posting candidates and explicitly gated sandbox dispatch."""
import json
from abenext_connect.licensing_v2 import guard
from . import online_licensing, posting_licensing as posting
from abenext_connect.sync import dispatch
from . import online_write
import frappe
from frappe.utils import now_datetime
from . import desktop_probe as probe
from . import online_api as online
from . import online_review as engine
from . import online_snapshot_access as snapshots
from abenext_connect.intelligence import approval_api as approvals
from abenext_connect.intelligence import approval_policy as rules
from abenext_connect.intelligence import draft_api as drafts
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope

DOCTYPE="Abenext Connect Online Export Plan"


def _view(row):
    candidate=json.loads(row.candidate_json)
    journal_state=frappe.db.get_value(store.DOCTYPE,row.operation_key,"state") or "Journal missing"
    return {"name":row.name,"review":row.review,"operation_key":row.operation_key,
            "reference":candidate["reference"],"entity":candidate["entity"],"total":candidate["total"],
            "currency":candidate["currency"],"state":row.state,"prepared_at":str(row.prepared_at),
            "journal_state":journal_state,"remote_id":row.get("remote_id") or "",
            "remote_revision":row.get("remote_revision") or "",
            "dispatch_enabled":False,"duplicate_check":json.loads(row.duplicate_json)}


@frappe.whitelist(methods=["GET"])
def available(configuration):
    cfg,company,owner=online._context(configuration)
    rows=frappe.get_all(approvals.REVIEW,filters={"configuration":cfg.name,
        "configuration_revision":str(cfg.modified),"status":"Approved for review"},
        fields=["name","draft","validation_payload"],order_by="creation desc",limit_page_length=100)
    return [{"name":r.name,"draft":r.draft} for r in rows if json.loads(r.validation_payload).get("provider")=="Online"]


@frappe.whitelist(methods=["POST"])
def prepare(review,confirmation):
    probe._admin()
    if confirmation!="PREPARE_ONLINE_BLOCKED_ONLY":
        frappe.throw("Confirm preparation only.",frappe.ValidationError)
    with probe._lock():
        row=approvals._read(review)
        cfg,company,owner=online._context(row.configuration)
        connection=online._doc(cfg,company,owner)
        doc=drafts._doc(row.draft)
        if (row.status!="Approved for review" or doc.review_status!=row.status
                or row.decided_by!=row.reviewer or not rules.independent(row.decided_by,row.submitted_by,row.reviewer)
                or not approvals._assigned(cfg.name,str(cfg.modified),row.reviewer)
                or row.configuration_revision!=str(cfg.modified) or doc.configuration!=cfg.name
                or doc.configuration_revision!=row.configuration_revision or doc.content_digest!=row.source_digest
                or int(doc.review_revision)!=row.draft_revision):
            frappe.throw("Current independent approval required.",frappe.PermissionError)
        validation=json.loads(row.validation_payload)
        payload=json.loads(row.review_payload)
        if (validation.get("provider")!="Online" or row.snapshot
                or rules.freeze(payload,cfg.name,row.draft_revision,row.source_digest,"",validation)!=row.review_digest
                or rules.freeze(json.loads(doc.review_payload),cfg.name,row.draft_revision,row.source_digest,"",validation)!=row.review_digest):
            frappe.throw("Frozen Online review differs.",frappe.ValidationError)
        try:
            snapshot,records=snapshots.load(doc,validation["online_snapshot"])
            if (snapshot.content_digest!=validation["snapshot_digest"] or snapshot.realm_id!=validation.get("realm_id")
                or snapshot.environment!=validation.get("environment")):
                raise ValueError("Snapshot changed")
            candidate=engine.prepare(payload,cfg.name,row.source_digest,row.submitted_by,records)
            if candidate["transaction_digest"]!=validation["transaction_digest"]:
                raise ValueError("Transaction digest differs")
            from . import online_licensing
            def inspect():
                bearer=online._access(connection)
                return engine.check_duplicate(connection.environment,connection.realm_id,bearer,candidate)
            check=online_licensing.lookup(customer=owner.name,company_scope=company.name,
                connection=connection,purpose="export_preflight",
                details={"review":row.name,"review_digest":row.review_digest,
                         "candidate":candidate["transaction_digest"]},invoke=inspect)
            if check["matches"]:
                raise ValueError("Possible duplicate transaction; no plan prepared")
        except (ValueError,KeyError) as exc:
            frappe.throw(str(exc),frappe.ValidationError)
        if not approvals._current(cfg.name,row.configuration_revision):
            frappe.throw("Configuration changed.",frappe.ValidationError)
        mapping=rules.fingerprint(connection.environment,connection.realm_id)
        logical=rules.fingerprint(candidate["entity"],candidate["reference"].casefold())
        scope=Scope(owner.name,"quickbooks_online",mapping,candidate["entity"],logical)
        operation=rules.fingerprint("online-create-v1",store.scope_key(scope))
        name=rules.fingerprint("online-plan-v1",operation,row.review_digest)
        if frappe.db.exists(DOCTYPE,name):
            return _view(frappe.get_doc(DOCTYPE,name))
        if frappe.db.exists(DOCTYPE,{"operation_key":operation}):
            frappe.throw("Another plan exists for this document number. Review conflict.",frappe.ValidationError)
        op=store.ensure(operation,scope)
        if op.state!="Pending":
            frappe.throw("Existing operation requires reconciliation.",frappe.ValidationError)
        plan=frappe.get_doc({"doctype":DOCTYPE,"name":name,"review":row.name,"configuration":cfg.name,
            "customer":owner.name,"company_scope":company.name,"review_digest":row.review_digest,
            "operation_key":operation,"candidate_json":json.dumps(candidate),"duplicate_json":json.dumps(check),
            "prepared_at":now_datetime(),"prepared_by":frappe.session.user,"state":"Prepared - blocked"})
        plan.insert(ignore_permissions=True,set_name=name)
        frappe.db.commit()
        return _view(plan)


@frappe.whitelist(methods=["GET"])
def history(configuration):
    cfg,company,owner=online._context(configuration)
    rows=frappe.get_all(DOCTYPE,filters={"configuration":cfg.name,"company_scope":company.name,
        "customer":owner.name},fields=["name"],order_by="creation desc",limit_page_length=50)
    return [_view(frappe.get_doc(DOCTYPE,r.name)) for r in rows]


@frappe.whitelist(methods=["POST"])
def dispatch_sandbox(plan,confirmation):
    """Explicit one-off sandbox write only; central signed grant required."""
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_SANDBOX_ACCOUNTING_POST":
        frappe.throw("Confirm one sandbox posting.",frappe.ValidationError)
    return _dispatch(plan,production=False)


def _owner_approved(row,cfg,company,owner,connection):
    # Owner must approve the exact frozen plan, tenant, realm and connection
    # generation in site configuration. No commercial entitlement is issued.
    key=rules.fingerprint("online-production-owner-v1",row.name,row.review_digest,
        owner.name,company.name,cfg.name,str(cfg.modified),connection.realm_id,
        connection.connection_generation)
    allowed=frappe.conf.get("abenext_connect_online_owner_approved_operations")
    if (frappe.conf.get("abenext_connect_online_production_write_verified") is not True
        or not isinstance(allowed,list) or key not in allowed):
        raise PermissionError("Exact owner-approved production operation required")


@frappe.whitelist(methods=["POST"])
def production_approval_reference(plan):
    probe._admin()
    row=frappe.get_doc(DOCTYPE,plan)
    cfg,company,owner=online._context(row.configuration)
    connection=online._doc(cfg,company,owner)
    if connection.environment!="Production" or row.customer!=owner.name or row.company_scope!=company.name:
        raise PermissionError("Current production plan required")
    return {"approval_reference":rules.fingerprint("online-production-owner-v1",row.name,row.review_digest,
        owner.name,company.name,cfg.name,str(cfg.modified),connection.realm_id,
        connection.connection_generation),"authorized":False}


@frappe.whitelist(methods=["POST"])
def dispatch_production(plan,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_REAL_ACCOUNTING_POST":
        raise ValueError("Confirm this exact real accounting transaction")
    return _dispatch(plan,production=True)


def _dispatch(plan,*,production):
    probe._admin()
    environment="Production" if production else "Sandbox"
    initial=frappe.get_doc(DOCTYPE,plan)
    cfg,company,owner=online._context(initial.configuration)
    connection=online._doc(cfg,company,owner)
    if connection.environment!=environment or initial.customer!=owner.name or initial.company_scope!=company.name:
        raise PermissionError("Current company and environment required")
    guard.require_scope("connect.finance",owner.name,company.name)
    if frappe.db.get_value(store.DOCTYPE,initial.operation_key,"state")!="Pending":
        raise ValueError("Existing operation requires reconciliation; no repeat")
    if production:
        _owner_approved(initial,cfg,company,owner,connection)
    else:
        if frappe.conf.get("abenext_connect_online_sandbox_write_verified") is not True:
            raise PermissionError("Sandbox write infrastructure not verified")
    # Re-run existing independent approval and duplicate preflight.
    prepared=prepare(initial.review,"PREPARE_ONLINE_BLOCKED_ONLY")
    if prepared["name"]!=initial.name:frappe.throw("Plan identity changed.",frappe.ValidationError)
    with probe._lock():
        row=frappe.get_doc(DOCTYPE,plan)
        candidate=json.loads(row.candidate_json)
        cfg,company,owner=online._context(row.configuration)
        connection=online._doc(cfg,company,owner)
        generation=connection.connection_generation
        mapping=rules.fingerprint(connection.environment,connection.realm_id)
        logical=rules.fingerprint(candidate["entity"],candidate["reference"].casefold())
        scope=Scope(owner.name,"quickbooks_online",mapping,candidate["entity"],logical)
        expected=rules.fingerprint("online-create-v1",store.scope_key(scope))
        if row.operation_key!=expected:raise ValueError("Operation differs")
        transfer={"bearer":None,"grant":None,"verified":False}
        def authorize():
            current,co,ow=online._context(row.configuration)
            live=online._doc(current,co,ow)
            guard.require_scope("connect.finance",ow.name,co.name)
            if production:
                _owner_approved(row,current,co,ow,live)
            else:
                if frappe.conf.get("abenext_connect_online_sandbox_write_verified") is not True:
                    raise PermissionError("Sandbox infrastructure not verified")
            review=approvals._read(row.review)
            doc=drafts._doc(review.draft)
            validation=json.loads(review.validation_payload)
            payload=json.loads(review.review_payload)
            if (live.environment!=environment or not live.authorized or live.connection_generation!=generation
                or live.realm_id!=connection.realm_id or co.name!=company.name or ow.name!=owner.name
                or str(current.modified)!=str(cfg.modified) or review.review_digest!=row.review_digest
                or review.status!="Approved for review" or doc.review_status!=review.status
                or doc.content_digest!=review.source_digest or int(doc.review_revision)!=review.draft_revision
                or not approvals._assigned(current.name,str(current.modified),review.reviewer)
                or review.decided_by!=review.reviewer
                or not rules.independent(review.decided_by,review.submitted_by,review.reviewer)
                or rules.freeze(payload,current.name,review.draft_revision,review.source_digest,"",validation)!=row.review_digest
                or rules.freeze(json.loads(doc.review_payload),current.name,review.draft_revision,review.source_digest,"",validation)!=row.review_digest):
                raise ValueError("Current accounting approval required")
            snapshot,records=snapshots.load(doc,validation["online_snapshot"])
            if engine.prepare(payload,current.name,review.source_digest,review.submitted_by,records)!=candidate:
                raise ValueError("Frozen candidate changed")
        grant_args=posting.arguments(customer=owner.name,company_scope=company.name,operation_id=expected,
            provider="Online",configuration=cfg.name,revision=str(cfg.modified),generation=generation,
            review_digest=row.review_digest,wire=online_write.wire(candidate),environment=environment,mapping=mapping)
        def preflight():
            from . import online_protocol as q
            def inspect():
                bearer=online._access(connection)
                q.company_info(environment,connection.realm_id,bearer,cfg.company_hint)
                if engine.check_duplicate(environment,connection.realm_id,bearer,candidate)["matches"]:
                    raise ValueError("Possible duplicate")
                transfer["bearer"]=bearer
                return candidate
            return online_licensing.lookup(customer=owner.name,company_scope=company.name,
                connection=connection,purpose="posting_preflight",details={"operation":expected,
                "review":row.review_digest,"wire":grant_args["payload"]["wire_digest"]},invoke=inspect)
        def reserve(evidence):
            if evidence!=candidate or not transfer["bearer"]:
                raise ValueError("Frozen preflight differs")
            transfer["grant"]=posting.reserve(grant_args)
        def transmit(evidence):
            authorize()
            if evidence!=candidate or not transfer["bearer"]:
                raise ValueError("Frozen preflight differs")
            posting.begin(transfer["grant"],grant_args)
            return online_write.create(environment,connection.realm_id,transfer["bearer"],evidence,expected,production=production)
        def verify(evidence,ack):
            # An independent provider read has its own fresh grant. Expiry
            # blocks new reads; the already-started posting is held if needed.
            proof=online_licensing.lookup(customer=owner.name,company_scope=company.name,
                connection=connection,purpose="posting_readback",
                details={"operation":expected,"ack":rules.fingerprint(ack)},
                invoke=lambda:online_write.read_back(environment,connection.realm_id,transfer["bearer"],evidence,ack,production=production))
            if proof["verified"] is not True:return False
            transfer["verified"]=True
            frappe.db.set_value(DOCTYPE,row.name,{"remote_id":proof["id"],"remote_revision":proof["sync_token"]})
            return True
        try:
            result=dispatch.execute(journal=dispatch.FrappeJournal(),operation=expected,scope=scope,
                authorize=authorize,preflight=preflight,reserve=reserve,transmit=transmit,read_back=verify)
        except Exception:
            posting.settle(transfer["grant"],"used" if transfer["verified"] else "unknown")
            raise
        posting.settle(transfer["grant"],"used")
        return result

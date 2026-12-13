"""Expiring QBWC write session, with separate exact owner-approved production scope."""
import hmac
import json
import secrets
import time
from uuid import NAMESPACE_URL,uuid5
from xml.etree import ElementTree as ET
import frappe
from werkzeug.wrappers import Response
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from . import desktop_licensing as read_licensing, posting_licensing as posting
from abenext_connect.intelligence import approval_policy as rules
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope
from . import desktop_probe as probe,desktop_probe_protocol as protocol
from . import desktop_write_api as plans,desktop_registration as registration
from . import transaction_check_api as checks,export_preview_api as previews
from . import transaction_export as exporter,transaction_lookup as lookup
from . import desktop_session_policy as preflight,desktop_write_policy as verify

TTL=600
MODE="desktop_test_write"

def _context(plan,*,production=False):
    row=c._get(plans.DOCTYPE,plan)
    cfg,company,owner=registration._scope(row.configuration)
    reg=c._get(registration.DOCTYPE,row.registration)
    if (not registration._current(reg) or reg.configuration!=cfg.name or row.customer!=owner.name or row.company_scope!=company.name
        or row.configuration_revision!=str(cfg.modified) or row.company_file!=reg.company_file or row.registration_generation!=reg.generation):
        raise ValueError("Posting plan scope changed")
    guard.require_scope("connect.finance",owner.name,company.name)
    mapping=rules.fingerprint(company.name,reg.company_file,cfg.company_hint.casefold())
    if production:
        reference=_owner_reference(row,cfg,company,owner,reg)
        allowed=frappe.conf.get("abenext_connect_desktop_owner_approved_operations")
        if frappe.conf.get("abenext_connect_desktop_production_write_verified") is not True or not isinstance(allowed,list) or reference not in allowed:
            raise PermissionError("Exact owner-approved Desktop operation required")
    else:
        allowed=frappe.conf.get("abenext_connect_desktop_test_write_scopes")
        if frappe.conf.get("abenext_connect_desktop_test_write_verified") is not True or not isinstance(allowed,list) or mapping not in allowed:
            raise ValueError("Isolated test company not verified")
    checked=checks.check_review(row.review,cfg,reg.company_file)
    review=frappe.get_doc(checks.approvals.REVIEW,row.review)
    draft=frappe.get_doc("Abenext Connect Document Draft",review.draft)
    validation=json.loads(review.validation_payload)
    if (checked["digest"]!=row.review_digest or draft.configuration!=cfg.name or draft.configuration_revision!=str(cfg.modified)
        or draft.review_status!=review.status or int(draft.review_revision)!=review.draft_revision
        or draft.content_digest!=review.source_digest
        or rules.freeze(json.loads(draft.review_payload),cfg.name,review.draft_revision,review.source_digest,review.snapshot or "",validation)!=row.review_digest):
        raise ValueError("Frozen approval changed")
    saved=c._get(previews.DOCTYPE,row.preview)
    candidate=exporter.prepare(json.loads(review.review_payload),cfg.name,review.source_digest,review.submitted_by,saved.request_ref)
    if (saved.review!=review.name or saved.configuration!=cfg.name or saved.review_digest!=row.review_digest
        or candidate!=json.loads(saved.candidate_json) or candidate["xml_digest"]!=row.request_digest
        or candidate["transaction_digest"]!=validation.get("transaction_digest")):
        raise ValueError("Frozen candidate changed")
    items=preflight.identities(candidate)
    scope=Scope(owner.name,"quickbooks_desktop",mapping,candidate["operation"],rules.fingerprint(candidate["operation"],candidate["reference"].casefold()))
    if row.operation_key!=rules.fingerprint("desktop-create-v1",store.scope_key(scope)):raise ValueError("Operation identity changed")
    return row,cfg,scope,candidate,items

def _owner_reference(row,cfg,company,owner,reg):
    return rules.fingerprint("desktop-production-owner-v1",row.name,row.review_digest,row.request_digest,
        owner.name,company.name,cfg.name,str(cfg.modified),reg.name,reg.generation,reg.company_file)

@frappe.whitelist(methods=["POST"])
def production_approval_reference(plan):
    probe._admin()
    row=c._get(plans.DOCTYPE,plan)
    cfg,company,owner=registration._scope(row.configuration)
    reg=c._get(registration.DOCTYPE,row.registration)
    if (not registration._current(reg) or reg.configuration!=cfg.name or row.customer!=owner.name
        or row.company_scope!=company.name or row.configuration_revision!=str(cfg.modified)
        or row.registration_generation!=reg.generation or row.company_file!=reg.company_file):
        raise PermissionError("Current Desktop plan required")
    return {"approval_reference":_owner_reference(row,cfg,company,owner,reg),"authorized":False}

def _qwc(user,plan,*,production=False):
    # Separate application identity and endpoint; existing read-only files unchanged.
    owner=uuid5(NAMESPACE_URL,"abenext-connect:desktop-production-write" if production else "abenext-connect:desktop-test-write")
    root=protocol.safe_xml(protocol.qwc(protocol.site_origin(frappe.conf.get("host_name"),frappe.local.site),
        user,owner,uuid5(owner,str(frappe.local.site)+":"+plan),"Abenext approved live write" if production else "Abenext isolated test write"))
    root.find("AppURL").text=protocol.site_origin(frappe.conf.get("host_name"),frappe.local.site)+"/api/method/abenext_connect.finance.desktop_write_session.soap"
    root.find("AppDescription").text="One approved live invoice or bill only" if production else "One approved isolated test invoice or bill only"
    root.find("IsReadOnly").text="false"
    return ET.tostring(root,encoding="unicode",xml_declaration=True)

@frappe.whitelist(methods=["POST"])
def prepare(plan,confirmation):
    probe._admin()
    if confirmation not in ("AUTHORIZE_ONE_ISOLATED_DESKTOP_TEST_INVOICE","AUTHORIZE_ONE_ISOLATED_DESKTOP_TEST_BILL"):raise ValueError("Explicit test posting confirmation required")
    return _prepare(plan,confirmation,production=False)

@frappe.whitelist(methods=["POST"])
def prepare_production(plan,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_REAL_DESKTOP_POST":
        raise ValueError("Confirm one exact production posting")
    return _prepare(plan,confirmation,production=True)

def _prepare(plan,confirmation,*,production):
    probe._admin()
    with probe._lock():
        if probe._active():raise ValueError("Close current connector window first")
        from . import desktop_schedule
        if desktop_schedule.available():raise ValueError("Disable scheduled diagnostic first")
        row,cfg,scope,candidate,items=_context(plan,production=production)
        if not production and confirmation!=("AUTHORIZE_ONE_ISOLATED_DESKTOP_TEST_BILL" if candidate["operation"]=="BillAdd" else "AUTHORIZE_ONE_ISOLATED_DESKTOP_TEST_INVOICE"):raise ValueError("Confirmation does not match transaction type")
        op=store.ensure(row.operation_key,scope)
        if op.state!="Pending":raise ValueError("Existing operation requires reconciliation")
        user=secrets.token_hex(16);password=secrets.token_hex(24)
        qwc=_qwc(user,row.name,production=production)
        state={"mode":MODE,"production":production,"plan":row.name,"configuration":cfg.name,"configuration_modified":str(cfg.modified),
            "expected_path":row.company_file,"expected":cfg.company_hint,"expires":time.time()+TTL,
            "password_hash":probe._digest(password),"ticket":"","status":"Waiting","ref":"","error":"",
            "items":items,"accounts":[],"queue":[],"operation_key":row.operation_key,"scope":[scope.business,scope.integration,scope.mapping,scope.kind,scope.logical_id]}
        frappe.db.commit()
        probe._write(user,state);probe._cache().set_value(probe.ACTIVE,user,expires_in_sec=TTL)
        return {"username":user,"password":password,"qwc":qwc,"expires_in":TTL}

def _authenticate(params):
    user=params["strUserName"];password=params["strPassword"]
    if not probe._valid(user,32) or not probe._valid(password,48):return ["","nvu"]
    state=probe._read(user)
    if not state or state.get("mode")!=MODE or state["status"]!="Waiting" or not hmac.compare_digest(state["password_hash"],probe._digest(password)):
        return ["","nvu"]
    _context(state["plan"],production=state.get("production") is True)
    ticket=secrets.token_hex(32)
    state.update(ticket=ticket,password_hash="",status="Ready company")
    probe._write(user,state);probe._cache().set_value(probe._key("ticket",ticket),user,expires_in_sec=TTL)
    return [ticket,""]

def _unknown(state):
    # The database is authoritative even if cache was lost after dispatch.
    read_licensing.settle_pending(state,"unknown")
    posting.settle(state.pop("licence_post",None),"unknown")
    lease=state.get("lease")
    if not lease:return
    try:
        store.advance(state["operation_key"],Scope(*state["scope"]),lease,state["version"],"timeout")
        frappe.db.commit()
    except Exception:frappe.db.rollback()

def _step(operation,params,state):
    row,cfg,scope,candidate,items=_context(state["plan"],production=state.get("production") is True)
    if row.operation_key!=state["operation_key"] or list(state["scope"])!=[scope.business,scope.integration,scope.mapping,scope.kind,scope.logical_id]:
        raise ValueError("Operation changed")
    status=state["status"]
    bill=candidate["operation"]=="BillAdd"
    if operation=="sendRequestXML":
        from .master_preview import canonical_file
        if (canonical_file(params["strCompanyFileName"])!=row.company_file or params["qbXMLCountry"].upper()!="US"
            or not params["qbXMLMajorVers"].isdigit() or int(params["qbXMLMajorVers"])<13):
            raise ValueError("Exact US company and QBXML 13 required")
        if status not in ("Ready company","Ready preflight","Ready duplicate","Ready add","Ready readback") or state.get("licence_query"):
            raise ValueError("Request already issued or session not dispatchable")
        ref=secrets.token_hex(16);state["ref"]=ref
        def query(xml):
            read_licensing.authorize_query(state,state["ticket"],xml)
            return xml
        if status=="Ready company":
            state["status"]="Reading company";return query(protocol.company_query(ref,params["qbXMLMajorVers"],params["qbXMLMinorVers"]))
        if status=="Ready preflight":
            kind,identity=state["queue"].pop(0)
            state.update(status="Reading preflight",kind=kind,identity=identity)
            return query(preflight.query(kind,ref,identity,bill=bill))
        if status=="Ready duplicate":
            state["status"]="Reading duplicate"
            return query(lookup.query({"kind":"Vendor Bill" if bill else "Sales Invoice","reference":candidate["reference"],"party":candidate["party"]},ref))
        if status=="Ready add":
            if not state.get("verified_defaults") or not state.get("duplicate_clear"):raise ValueError("Missing live preflight")
            op=store.ensure(row.operation_key,scope)
            if op.state!="Pending":raise ValueError("Never repeat dispatch")
            grant_args=posting.arguments(customer=row.customer,company_scope=row.company_scope,
                operation_id=row.operation_key,provider="Desktop",configuration=cfg.name,
                revision=str(cfg.modified),generation=row.registration_generation,review_digest=row.review_digest,
                wire=candidate["xml"].encode(),environment="Production" if state.get("production") is True else "Sandbox",
                mapping=scope.mapping)
            # reserve commits; reacquire/check the business journal afterwards.
            state["licence_post"]=posting.reserve(grant_args)
            op=store.ensure(row.operation_key,scope)
            if op.state!="Pending":raise ValueError("Never repeat dispatch")
            op=store.acquire(row.operation_key,scope,op.version)
            # Claim and dispatch in one durable DB transaction before any Add is returned.
            op=store.advance(row.operation_key,scope,op.lease,op.version,"dispatch")
            frappe.db.commit()
            state.update(status="Reading add",lease=op.lease,version=op.version,ref=candidate["request_ref"])
            posting.begin(state["licence_post"],grant_args)
            return candidate["xml"]
        if status=="Ready readback":
            if not state.get("licence_post") or not state.get("lease"):
                raise ValueError("Missing durable posting fence")
            state["status"]="Reading readback";return query(verify.request(candidate,state["ack"]["txn_id"],ref))
        return ""
    if operation!="receiveResponseXML":return probe._invalid(operation)
    if params["hresult"].strip().lower() not in ("","0","0x00000000"):raise ValueError("Provider error")
    xml=params["response"];ref=state["ref"]
    if status in ("Reading company","Reading preflight","Reading duplicate","Reading readback"):
        if (state.get("licence_query") or {}).get("ref")!=ref:
            raise ValueError("Missing correlated query grant")
    if status=="Reading company":
        if not protocol.company_matches(xml,ref,cfg.company_hint):raise ValueError("Company differs")
        state.update(status="Ready preflight",queue=[["Preferences",None],["Vendor" if bill else "Customer",candidate["party"]]]+[["ItemService",x] for x in items]+[["Account",None]])
        return 10
    if status=="Reading preflight":
        kind,identity=state["kind"],state["identity"]
        if kind=="Preferences":preflight.preferences(ref,xml)
        elif kind in ("Customer","Vendor"):preflight.customer(ref,xml,identity,bill=bill)
        elif kind=="ItemService":
            account=preflight.item(ref,xml,identity,bill=bill)
            if account not in state["accounts"]:
                state["accounts"].append(account);state["queue"].append(["Account",account])
        elif kind=="Account":
            if identity is None:preflight.receivable(ref,xml,bill=bill)
            else:preflight.income(ref,xml,identity,bill=bill)
        if state["queue"]:state["status"]="Ready preflight"
        else:state.update(status="Ready duplicate",verified_defaults=True)
        return 40
    if status=="Reading duplicate":
        preflight.duplicate(candidate,ref,xml);state.update(status="Ready add",duplicate_clear=True);return 60
    if status=="Reading add":
        if not state.get("licence_post") or not state.get("lease"):
            raise ValueError("Missing posting fence")
        state["ack"]=exporter.inspect_acknowledgement(xml,candidate)
        state["status"]="Ready readback";return 80
    if status=="Reading readback":
        proof=verify.verify(candidate,state["ack"],xml,ref,verified_currency="USD")
        frappe.db.set_value(plans.DOCTYPE,row.name,{"remote_id":proof["txn_id"],"remote_revision":proof["edit_sequence"]})
        store.advance(row.operation_key,scope,state["lease"],state["version"],"acknowledge")
        frappe.db.commit();state["status"]="Complete"
        posting.settle(state.pop("licence_post",None),"used")
        return 100
    return -1

def _callback(operation,params):
    ticket=params.get("ticket","")
    if not probe._valid(ticket,64):return probe._invalid(operation)
    user=probe._cache().get_value(probe._key("ticket",ticket))
    state=probe._read(user)
    if not state or state.get("mode")!=MODE or not hmac.compare_digest(state["ticket"],ticket):return probe._invalid(operation)
    if operation=="getLastError":return state["error"] or "No test write error"
    if operation in ("closeConnection","connectionError"):
        if state["status"]!="Complete":_unknown(state)
        probe._clear_active()
        return "Test session closed" if operation=="closeConnection" else "done"
    try:
        result=_step(operation,params,state)
        if operation=="receiveResponseXML" and type(result) is int and result>0:
            read_licensing.settle_pending(state,"used")
        probe._write(user,state)
        return result
    except Exception:
        frappe.db.rollback();_unknown(state)
        state.update(status="Failed",error="Test posting blocked or outcome requires reconciliation.")
        probe._write(user,state)
        return probe._invalid(operation)

@frappe.whitelist(allow_guest=True,methods=["POST"])
def soap():
    if not (frappe.conf.get("abenext_connect_desktop_test_write_verified") is True or frappe.conf.get("abenext_connect_desktop_production_write_verified") is True):
        return Response("Test write unavailable",status=403)
    try:
        if not frappe.request.content_length or frappe.request.content_length>protocol.MAX_XML:raise ValueError("Invalid size")
        ns,operation,params=protocol.parse_soap(frappe.request.get_data(cache=True))
        with probe._lock():
            state=probe._read(probe._active())
            if not state or state.get("mode")!=MODE:return Response("Test write unavailable",status=403)
            if operation in ("serverVersion","clientVersion"):value="1.0" if operation=="serverVersion" else ""
            elif operation=="authenticate":value=_authenticate(params)
            else:value=_callback(operation,params)
        return Response(protocol.soap_response(ns,operation,value),content_type=("application/soap+xml" if ns==protocol.SOAP12 else "text/xml")+"; charset=utf-8",headers={"Cache-Control":"no-store"})
    except Exception:
        frappe.db.rollback();return Response("Test write unavailable",status=503)

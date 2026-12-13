"""Durable local operation fence and settlement outbox.

No local usage balance, paid-through calculation or grant minting. The caller
must have independently verified its business scope, consent and provider
operation. Call only from a clean transaction: this journal commits before
network activity, so a crash can never trigger a blind provider retry.
"""
import hashlib
import json
import time
import frappe
from . import service,client,operation_policy as policy
from .reference import canonical

DOCTYPE="Abenext Connect Licence Operation"


def _key(licence_id,operation_id):
    return hashlib.sha256(canonical([licence_id,operation_id])).hexdigest()


def _context(customer,company_scope):
    from abenext_connect import customer_api as c
    company=c._active(c._get(c.COMPANY,company_scope))
    owner=c._active(c._get(c.CUSTOMER,customer))
    if company.customer!=owner.name:
        raise client.ClientError("Company scope differs")
    return company,owner


def _active(feature):
    state,ent=service.state()
    if state.state not in ("active","grace") or not ent or feature not in ent["features"]:
        raise client.ClientError("Connect entitlement required")
    return ent,state


def _verify(doc,operation,envelope):
    ent,state=_active(operation["feature"])
    return client.checked_grant(envelope,service.keys(doc),service.me(doc),doc.licence_id,
        ent["customer_id"],operation,state.revocation_epoch)


def _load(key):
    return frappe.get_doc(DOCTYPE,key)


def completed_used(*,customer,company_scope,feature,action,operation_id,payload,units=0):
    """Acknowledge an exact, durably completed receive without reapplying it.

    Never returns true for uncertain, reserved, or mismatched operations.
    """
    _context(customer,company_scope)
    _active(feature)
    op=policy.operation(feature,action,operation_id,company_scope,payload,units)
    with service.lock():
        doc=service.row()
        name=_key(doc.licence_id,operation_id)
        if not frappe.db.exists(DOCTYPE,name):return False
        record=_load(name)
        if (record.operation_json!=canonical(op).decode() or record.customer!=customer
                or record.company_scope!=company_scope or record.installation_id!=doc.installation_id
                or record.licence_id!=doc.licence_id):
            raise client.ClientError("Existing operation binding differs")
        return (record.state=="Settled" or record.state=="Settlement pending") and record.outcome=="used" and int(record.units_used or 0)==units


def reserve(*,customer,company_scope,feature,action,operation_id,payload,units=0):
    _context(customer,company_scope)
    op=policy.operation(feature,action,operation_id,company_scope,payload,units)
    with service.lock():
        _active(feature)
        doc=service.row()
        name=_key(doc.licence_id,operation_id)
        frozen=canonical(op).decode()
        if not frappe.db.exists(DOCTYPE,name):
            record=frappe.get_doc({"doctype":DOCTYPE,"name":name,"licence_id":doc.licence_id,
                "installation_id":doc.installation_id,"operation_id":operation_id,"operation_json":frozen,
                "customer":customer,"company_scope":company_scope,"state":"Requested"})
            record.insert(ignore_permissions=True,set_name=name)
            frappe.db.commit()
        record=_load(name)
        if (record.operation_json!=frozen or record.customer!=customer or record.company_scope!=company_scope
                or record.installation_id!=doc.installation_id or not policy.can_reserve(record.state)):
            raise client.ClientError("Existing operation requires reconciliation; no repeat")
        return _request_reserved(record,op)


def _request_reserved(record,op):
    """Caller holds the installation lock; only never-started records."""
    if not policy.can_reserve(record.state):raise client.ClientError("Operation already started")
    # Always request centrally on an explicit attempt. This renews an
    # expired RESERVED grant with the original operation ID, not a new ID.
    reply=service.signed("grant",op)
    envelope=reply["grant"]
    p=_verify(service.row(),op,envelope)
    if record.grant_id and (record.grant_id!=p["grant_id"] or record.reservation_id!=p["reservation_id"]):
        raise client.ClientError("Central reservation identity changed")
    frappe.db.set_value(DOCTYPE,record.name,{"state":"Reserved","grant_id":p["grant_id"],"reservation_id":p["reservation_id"],
        "grant_json":json.dumps(envelope),"expires_epoch":str(p["expires_at"])})
    frappe.db.commit()
    return record.name


def begin(name,*,customer,company_scope,feature,action,operation_id,payload,units=0):
    """Durably fence immediately before the external action."""
    _context(customer,company_scope)
    op=policy.operation(feature,action,operation_id,company_scope,payload,units)
    with service.lock():
        doc=service.row();record=_load(name)
        if (record.state!="Reserved" or record.licence_id!=doc.licence_id or record.installation_id!=doc.installation_id
                or record.customer!=customer or record.company_scope!=company_scope
                or record.operation_json!=canonical(op).decode() or name!=_key(doc.licence_id,operation_id)):
            raise client.ClientError("Operation is not dispatchable")
        # A delay between reserve and begin can expire an otherwise unused
        # grant. Renew the same operation/reservation under the same lock.
        if int(record.expires_epoch or 0)<=int(time.time()):
            _active(feature)
            _request_reserved(record,op)
            doc=service.row();record=_load(name)
        p=_verify(doc,op,json.loads(record.grant_json))
        if p["grant_id"]!=record.grant_id or p["reservation_id"]!=record.reservation_id:
            raise client.ClientError("Reservation mismatch")
        frappe.db.set_value(DOCTYPE,name,{"state":"Started","started_epoch":str(int(time.time()))})
        frappe.db.commit()
    # No provider call has happened yet. If the post-commit check fails,
    # release only this provably unused grant. Never renew a Started record.
    try:
        _verify(service.row(),op,json.loads(record.grant_json))
    except Exception:
        try:finish(name,"unused")
        except Exception:frappe.db.rollback()
        raise
    return p


def verify_started(name,*,customer,company_scope,feature,action,operation_id,payload,units=0):
    """Recheck an already-started grant before its first irreversible transfer.

    Does not reserve, renew, change state or permit a replay.
    """
    _context(customer,company_scope)
    op=policy.operation(feature,action,operation_id,company_scope,payload,units)
    with service.lock():
        doc=service.row()
        record=_load(name)
        if (not doc or record.state!="Started" or record.licence_id!=doc.licence_id
                or record.installation_id!=doc.installation_id or record.customer!=customer
                or record.company_scope!=company_scope or record.operation_json!=canonical(op).decode()
                or name!=_key(doc.licence_id,operation_id)):
            raise client.ClientError("Started grant binding differs")
        p=_verify(doc,op,json.loads(record.grant_json))
        if p["grant_id"]!=record.grant_id or p["reservation_id"]!=record.reservation_id:
            raise client.ClientError("Reservation mismatch")
        return p


def _submit_settlement(record):
    doc=service.row()
    if record.licence_id!=doc.licence_id or record.installation_id!=doc.installation_id:
        raise client.ClientError("Original installation required for settlement")
    body={"grant_id":record.grant_id,"operation_id":record.operation_id,"outcome":record.outcome}
    if record.outcome=="used":body["units_used"]=int(record.units_used or 0)
    reply=service.signed("settle",body)
    expected={"used":"settled","unused":"released","unknown":"held_for_reconciliation"}[record.outcome]
    expected_units=int(record.units_used or 0) if record.outcome=="used" else 0
    if reply["grant_id"]!=record.grant_id or reply["reservation"]!=expected or reply["units_charged"]!=expected_units:
        raise client.ClientError("Unexpected settlement reply")
    frappe.db.set_value(DOCTYPE,record.name,{"state":{"used":"Settled","unused":"Released","unknown":"Held"}[record.outcome]})
    frappe.db.commit()
    return reply


def finish(name,outcome,units_used=0):
    """Internal trusted outcome evidence only. Settling remains legal after expiry/read-only."""
    with service.lock():
        record=_load(name)
        doc=service.row()
        if not doc or record.licence_id!=doc.licence_id or record.installation_id!=doc.installation_id:
            raise client.ClientError("Original installation required for settlement")
        op=json.loads(record.operation_json)
        if type(units_used) is not int or not 0<=units_used<=op.get("units",0) or (outcome!="used" and units_used):
            raise client.ClientError("Invalid settlement units")
        # These terminal states are written only after a validated central reply.
        # An exact duplicate settlement is idempotent, not a fresh provider attempt.
        if record.state in ("Settled","Released"):
            if record.outcome!=outcome or int(record.units_used or 0)!=units_used:
                raise client.ClientError("Completed settlement cannot change")
            return {"ok":True,"grant_id":record.grant_id,
                    "reservation":"settled" if record.state=="Settled" else "released",
                    "units_charged":units_used}
        if not policy.outcome_allowed(record.state,record.outcome,outcome):
            raise client.ClientError("Outcome cannot be changed or blindly repeated")
        if record.outcome==outcome and record.state in ("Settlement pending","Held") and int(record.units_used or 0)!=units_used:
            raise client.ClientError("Settlement units cannot change")
        frappe.db.set_value(DOCTYPE,name,{"state":"Settlement pending","outcome":outcome,"units_used":units_used})
        frappe.db.commit()
        try:return _submit_settlement(_load(name))
        except Exception:
            frappe.db.rollback()
            # Retain the durable outcome; retry settlement only, never send.
            return {"ok":False,"settlement_pending":True}


def execute(*,customer,company_scope,feature,action,operation_id,payload,invoke,units=0,before_invoke=None):
    """One provider attempt; invoke returns authenticated evidence of use."""
    args=dict(customer=customer,company_scope=company_scope,feature=feature,action=action,
        operation_id=operation_id,payload=payload,units=units)
    name=reserve(**args)
    return execute_reserved(name,args,invoke,before_invoke=before_invoke)


def execute_reserved(name,args,invoke,*,before_invoke=None):
    """Execute the exact reserved operation. before_invoke must never contact a provider."""
    begin(name,**args)
    try:
        if before_invoke is not None:before_invoke()
        verify_started(name,**args)
    except Exception:
        frappe.db.rollback()
        # This invocation has not crossed the provider boundary.
        finish(name,"unused")
        raise
    try:
        result=invoke()
    except Exception:
        frappe.db.rollback()
        finish(name,"unknown")
        raise
    finish(name,"used",args.get("units",0))
    return result


def reconcile_tick():
    """Only finish pending central settlements; never re-dispatch a provider."""
    if not frappe.db.exists("DocType",DOCTYPE):return
    for item in frappe.get_all(DOCTYPE,filters={"state":"Settlement pending"},fields=["name"],order_by="modified asc",limit_page_length=20):
        try:
            with service.lock():
                record=_load(item.name)
                if record.state=="Settlement pending":_submit_settlement(record)
        except Exception:frappe.db.rollback()
    # The contract measures the hold deadline from grant expiry, not
    # dispatch start. Select expired grants first; never redispatch.
    cutoff=int(time.time())-86400
    for item in frappe.get_all(DOCTYPE,filters={"state":"Started","expires_epoch":["<=",str(cutoff)]},
            fields=["name","expires_epoch"],order_by="expires_epoch asc, creation asc",limit_page_length=20):
        try:
            expiry=int(item.expires_epoch or 0)
            if expiry>0 and expiry<=cutoff:finish(item.name,"unknown")
        except Exception:frappe.db.rollback()

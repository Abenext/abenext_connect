"""Central v2 grant fence for the existing Desktop read-only SOAP engine.

No caller-supplied QBXML, no posting, no local grant or automatic replay.
The existing authenticated ticket and exact configuration bind the operation;
the central server owns the reservation and all commercial decisions.
"""
import hashlib
import frappe
from abenext_connect.licensing_v2 import guard, usage, client
from . import desktop_probe_protocol as protocol

FEATURE="connect.finance"


def require_configuration(configuration,revision):
    # Import lazily: registration already imports desktop_probe.
    from . import desktop_registration
    cfg,company,owner=desktop_registration._scope(configuration)
    if str(cfg.modified)!=revision:
        raise client.ClientError("Desktop configuration revision changed")
    guard.require_scope(FEATURE,owner.name,company.name)
    return cfg,company,owner


def configuration_available(configuration,revision):
    try:
        require_configuration(configuration,revision)
        return True
    except Exception:
        return False


def authorize_query(state,ticket,xml):
    cfg,company,owner=require_configuration(state["configuration"],state["configuration_modified"])
    protocol.require_query_only(xml)
    ref=state["ref"]
    root=protocol.safe_xml(xml)
    if not ref or any(node.get("requestID")!=ref for node in root[0]):
        raise client.ClientError("Desktop query reference differs")
    # Ticket/reference are local random identifiers, not commercial scope.
    # Hash only the fixed XML bytes; raw company data is never sent centrally.
    operation=hashlib.sha256(("desktop-read-v2:"+ticket+":"+ref).encode()).hexdigest()
    args=dict(customer=owner.name,company_scope=company.name,feature=FEATURE,
        action="sync",operation_id=operation,payload={
            "configuration":cfg.name,"revision":state["configuration_modified"],
            "mode":state["mode"],"reference":ref,
            "file_digest":hashlib.sha256(state["expected_path"].encode()).hexdigest(),
            "xml_digest":hashlib.sha256(xml.encode()).hexdigest(),
            "registration_generation":state.get("registration_generation","")})
    name=usage.reserve(**args)
    # After this durable fence a lost SOAP reply is unknown, not retryable.
    usage.begin(name,**args)
    state["licence_query"]={"journal":name,"ref":ref}


def pending_matches(state):
    pending=state.get("licence_query")
    return bool(pending and pending.get("ref")==state.get("ref") and
        state.get("status") in ("Checking company","Reading master check","Reading income check",
        "Reading bank check","Reading transaction check","Reading snapshot","Reading master preview"))


def settle_pending(state,outcome):
    pending=state.pop("licence_query",None)
    if not pending:return
    try:
        # Zero units: Desktop sync is an approved unmetered feature.
        usage.finish(pending["journal"],outcome,0)
    except Exception:
        # The persisted Started/settlement-pending fence survives loss of
        # cache, close, expiry, revocation or a central transport error.
        frappe.db.rollback()

"""Exact frozen financial posting grant; no independent authority or retry."""
import hashlib
from abenext_connect.licensing_v2 import usage


def arguments(*,customer,company_scope,operation_id,provider,configuration,revision,
              generation,review_digest,wire,environment,mapping):
    if provider not in ("Desktop","Online") or not isinstance(wire,bytes) or not wire:
        raise ValueError("Exact provider posting bytes required")
    return dict(customer=customer,company_scope=company_scope,feature="connect.finance",
        action="sync",operation_id=operation_id,payload={"provider":provider,
            "configuration":configuration,"revision":revision,"generation":generation,
            "review_digest":review_digest,"wire_digest":hashlib.sha256(wire).hexdigest(),
            "environment":environment,"mapping":mapping})


def reserve(args):
    return usage.reserve(**args)


def begin(name,args):
    # Must follow the durable business dispatch fence, immediately before
    # transport or returning the exact Add XML to the authenticated QBWC.
    usage.begin(name,**args)


def settle(name,outcome):
    if not name:return
    try:
        # Unmetered sync. The central outbox is durable; no new posting
        # is authorized by settling, even after licence/grant expiry.
        usage.finish(name,outcome,0)
    except Exception:
        import frappe
        frappe.db.rollback()

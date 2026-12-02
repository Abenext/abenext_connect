"""Internal Frappe transactional operation store.

The caller must verify the company/folder scope, entitlement and authorization.
No method is whitelisted. Never dispatch a provider write until the claim and
Dispatched state have been committed by the executor; a timeout is unknown,
not a failed write. Do not call from a transaction containing unrelated work.
"""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets

import frappe

from .operation import Operation, claim, transition
from .reconcile import Scope

DOCTYPE = "Abenext Connect Sync Operation"
LEASE_SECONDS = 120


def scope_key(scope):
    if not isinstance(scope, Scope):
        raise ValueError("Validated scope required")
    return hashlib.sha256(json.dumps(
        [scope.business, scope.integration, scope.mapping, scope.kind, scope.logical_id],
        ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")).hexdigest()


def _now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _lock_row(key, scope):
    Operation(key)
    expected = scope_key(scope)
    rows = frappe.db.sql(
        """SELECT name, scope_key, integration, state, attempt, version, lease, lease_until
           FROM `tabAbenext Connect Sync Operation`
           WHERE name=%s FOR UPDATE""",
        (key,), as_dict=True)
    if not rows:
        return None
    row = rows[0]
    if row.scope_key != expected or row.integration != scope.integration:
        raise ValueError("Operation scope mismatch")
    return row


def ensure(key, scope):
    """Create a unique journal entry. Caller must commit or roll back.

    Concurrent insertion of the same key can raise DuplicateEntryError; the
    caller rolls back its transaction, then reads the existing entry again.
    """
    existing = _lock_row(key, scope)
    if existing:
        return _operation(existing)
    doc = frappe.get_doc({"doctype": DOCTYPE, "name": key, "scope_key": scope_key(scope),
                          "integration": scope.integration, "state": "Pending",
                          "attempt": 0, "version": 0})
    doc.insert(ignore_permissions=True, set_name=key)
    return Operation(key)


def _operation(row):
    return Operation(row.name, row.state, int(row.attempt), int(row.version), row.lease or "")


def _save(op, lease_until=None):
    frappe.db.set_value(DOCTYPE, op.key, {
        "state": op.state, "attempt": op.attempt, "version": op.version,
        "lease": op.lease, "lease_until": lease_until,
    })
    return op


def acquire(key, scope, expected_version):
    row = _lock_row(key, scope)
    if not row:
        raise ValueError("Unknown operation")
    op = claim(_operation(row), secrets.token_hex(32), expected_version)
    return _save(op, _now() + timedelta(seconds=LEASE_SECONDS))


def advance(key, scope, lease, expected_version, event):
    row = _lock_row(key, scope)
    if not row:
        raise ValueError("Unknown operation")
    # A worker cannot dispatch or acknowledge with an expired lease. A late
    # response is evidence for reconciliation, not authority to overwrite.
    deadline = row.lease_until
    if event not in ("verified_applied", "verified_not_applied", "conflict", "lease_expired"):
        if not deadline or deadline <= _now():
            raise ValueError("Lease expired; reconcile before retry")
    if event == "lease_expired" and deadline and deadline > _now():
        raise ValueError("Lease has not expired")
    if event in ("verified_applied", "verified_not_applied", "conflict") and row.state != "Unknown outcome":
        raise ValueError("Reconciliation requires an unknown outcome")
    op = transition(_operation(row), lease, expected_version, event)
    return _save(op, deadline if op.state in ("Claimed", "Dispatched", "Unknown outcome") else None)


def expire_claim(key, scope, expected_version):
    """Recover a claimed-but-never-dispatched operation after lease expiry."""
    row = _lock_row(key, scope)
    if (not row or row.state != "Claimed" or int(row.version) != expected_version
            or not row.lease_until or row.lease_until > _now()):
        raise ValueError("Claim is not expired")
    op = transition(_operation(row), row.lease, expected_version, "cancel")
    return _save(op)

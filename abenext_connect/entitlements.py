"""Fail closed until the generalized Server contract is published."""
from .catalog import MODULES

FEATURE_IDS = frozenset("connect." + key for _, key, _ in MODULES)


class UnconfiguredEntitlements:
    def allows(self, feature_id):
        return False


class DenyOnlyTestAdapter(UnconfiguredEntitlements):
    """Test-only adapter; never grants an entitlement."""


def require_feature(feature_id):
    import frappe

    if feature_id not in FEATURE_IDS or not UnconfiguredEntitlements().allows(feature_id):
        frappe.throw("Connect entitlement unavailable.", frappe.PermissionError)


def scoped_available(feature_id,customer,company_scope):
    """No local grants: a future central contract must authorize this tuple."""
    from .customer_scope import key
    import re
    if feature_id not in FEATURE_IDS or any(not isinstance(v,str) or not re.fullmatch(r"[a-f0-9]{64}",v) for v in (customer,company_scope)):
        return False
    # Explicit deny: do not reinterpret an AI-only or site-wide license as
    # customer authorization. Replace only after the central contract exists.
    return False


def require_scoped(feature_id,customer,company_scope):
    import frappe
    if not scoped_available(feature_id,customer,company_scope):
        frappe.throw("Customer Connect entitlement unavailable.",frappe.PermissionError)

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

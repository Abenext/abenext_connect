"""Compatibility names only. All runtime authorization uses the v2 guard."""
from .catalog import MODULES

FEATURE_IDS = frozenset("connect." + key for _, key, _ in MODULES)


class CentralEntitlements:
    def allows(self, feature_id):
        try:
            from .licensing_v2 import guard
            return feature_id in FEATURE_IDS and guard.allowed(feature_id)
        except Exception:
            return False


# Legacy import compatibility, not a second authorization implementation.
UnconfiguredEntitlements = CentralEntitlements


class DenyOnlyTestAdapter:
    """Offline test fixture; no runtime callers."""
    def allows(self, feature_id):
        return False


def require_feature(feature_id):
    from .licensing_v2 import guard
    guard.require_write(feature_id)


def scoped_available(feature_id,customer,company_scope):
    try:
        from .licensing_v2 import guard
        return guard.scoped_available(feature_id,customer,company_scope)
    except Exception:
        # Missing runtime, invalid scope, or unavailable verifier never grants access.
        return False


def require_scoped(feature_id,customer,company_scope):
    from .licensing_v2 import guard
    guard.require_scope(feature_id,customer,company_scope)

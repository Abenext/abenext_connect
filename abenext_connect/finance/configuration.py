"""Shared validation for persisted, non-secret QuickBooks setup drafts."""
import hashlib
import json

PROVIDERS = ("Desktop", "Online")
FREQUENCIES = ("Manual", "15 minutes", "30 minutes", "Hourly", "Daily")
MASTERS = ("sync_customers", "sync_vendors", "sync_accounts", "sync_items")
FIELDS = ("business_name", "provider", "company_hint", "frequency", *MASTERS)


def _label(value, field):
    if not isinstance(value, str) or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError(f"Invalid {field}.")
    value = value.strip()
    if not 1 <= len(value) <= 140:
        raise ValueError(f"{field} must contain 1–140 characters.")
    return value


def normalize(values):
    if not isinstance(values, dict) or set(values) != set(FIELDS):
        raise ValueError("Unexpected or missing configuration fields.")
    result = {k: values[k] for k in FIELDS}
    for k in ("business_name", "company_hint"):
        result[k] = _label(result[k], k.replace("_", " ").title())
    if result["provider"] not in PROVIDERS or result["frequency"] not in FREQUENCIES:
        raise ValueError("Select a supported provider and sync frequency.")
    for k in MASTERS:
        value = result[k]
        if type(value) not in (bool, int) or value not in (0, 1):
            raise ValueError("Master selections must be checkboxes.")
        result[k] = int(value)
    if not any(result[k] for k in MASTERS):
        raise ValueError("Select at least one master type.")
    return result


def configuration_key(values):
    values = normalize(values)
    identity = [values["business_name"].casefold(), values["provider"],
                values["company_hint"].casefold()]
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False).encode("utf-8")).hexdigest()


def readiness(values):
    values = normalize(values)
    provider_step = ("Generate Web Connector configuration and verify the QuickBooks company."
                     if values["provider"] == "Desktop"
                     else "Authorize Intuit OAuth and verify the selected realm.")
    return {
        "configuration_valid": True,
        "connection_verified": False,
        "status": "Not connected",
        "blockers": ["Connect entitlement contract unavailable.",
                     "Persistent synchronization transport is not implemented.", provider_step],
        "scheduled_sync_enabled": False,
        "financial_posting_enabled": False,
    }

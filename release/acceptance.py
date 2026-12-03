"""Offline acceptance evidence tracking; never grants runtime permissions."""
import re

REQUIRED = {
    "installer": ("isolated_bench", "backup_restore", "fresh_install", "upgrade", "cleanup"),
    "quickbooks": ("desktop_readback", "online_readback", "duplicate_prevention", "unknown_reconciliation"),
    "sharefile": ("scoped_import", "scoped_export", "version_conflict", "unknown_reconciliation"),
    "whatsapp": ("authenticated_ingress", "consent_revocation", "provider_delivery", "replay_rejection"),
    "bot_ai": ("approved_server_task", "sanitized_input", "human_review", "metering"),
    "engage": ("approved_contract", "recipient_ownership", "consent_revocation", "call_status"),
    "licensing": ("approved_contract", "signed_scoped_grant", "quota_race", "revocation", "settlement"),
    "acceptance": ("frappe_v15", "frappe_v16", "tenant_isolation", "browser", "scanner", "dependencies"),
}

def report(commit, evidence):
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Exact source commit required")
    if not isinstance(evidence, dict) or set(evidence) - set(REQUIRED):
        raise ValueError("Invalid evidence groups")
    result = {}
    for group, checks in REQUIRED.items():
        rows = evidence.get(group, {})
        if not isinstance(rows, dict) or set(rows) - set(checks):
            raise ValueError("Invalid evidence checks")
        missing = []
        for check in checks:
            row = rows.get(check)
            if not isinstance(row, dict) or row.get("commit") != commit or row.get("result") != "passed" or not isinstance(row.get("reference"), str) or not row["reference"].strip():
                missing.append(check)
        result[group] = {"missing": missing, "evidence_complete": not missing}
    return {"commit": commit, "workstreams": result,
            "evidence_complete": all(x["evidence_complete"] for x in result.values()),
            "production_ready": False, "runtime_authorization": False,
            "note": "References are operator assertions, not independently verified approvals."}

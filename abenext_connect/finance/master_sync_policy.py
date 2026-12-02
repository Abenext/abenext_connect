"""Name-only master mirror reconciliation; no provider mutation.

This does not claim to synchronize contact, account type, pricing, or
inventory fields. Remote revision changes are retained even when the
compared name is unchanged.
"""
from .master_changes import _required
from abenext_connect.sync.reconcile import Snapshot, Baseline, plan, Direction, Action
from abenext_connect.intelligence.approval_policy import fingerprint


def remote(rows,provider,kind,remote_id):
    field="id" if provider=="Online" else "list_id"
    version="sync_token" if provider=="Online" else "edit_sequence"
    found=[r for r in rows if r["kind"]==kind and r[field]==remote_id]
    if len(found)>1:raise ValueError("Duplicate provider identity")
    if not found:return None
    row=found[0]
    return {"id":remote_id,"name":_required(row["name"],256),"version":_required(row[version],90),
            "active":row["active"] is True}


def compare(mapping_id,local_name,local_revision,baseline_name,baseline_version,remote_id,observed,direction):
    direction=Direction(direction)
    local=Snapshot(mapping_id,str(local_revision),fingerprint(local_name))
    base=Baseline(Snapshot(mapping_id,"ack",fingerprint(baseline_name)),
                  Snapshot(remote_id,baseline_version,fingerprint(baseline_name)))
    if observed is not None and observed["id"]!=remote_id:
        raise ValueError("Remote identity changed")
    other=None if observed is None or not observed["active"] else Snapshot(remote_id,observed["version"],fingerprint(observed["name"]))
    decision=plan(local,other,base,direction=direction)
    return {"action":decision.action.value,"reason":decision.reason,"local_name":local_name,
            "baseline_name":baseline_name,"remote":observed,
            "provider_version_changed":bool(observed and observed["version"]!=baseline_version),
            "dispatch_enabled":False}


def accept_remote(result,explicit_conflict=False):
    if result["action"]==Action.IMPORT.value or (explicit_conflict and result["action"]==Action.CONFLICT.value):
        if result["remote"] and result["remote"]["active"]:
            return result["remote"]["name"],result["remote"]["version"]
    raise ValueError("No authorized remote name adoption for this decision")

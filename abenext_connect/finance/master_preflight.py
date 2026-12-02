"""Reconstruct an independently approved Desktop proposal from frozen data.

No executable write leaves this module; preflight uses correlated QBXML
queries and produces only a candidate hash. No provider acknowledgement
is inferred from a read response.
"""
from dataclasses import asdict
import hashlib
from . import master_changes as m, master_export as exporter, qbxml


def restore(result,scope,requester,reviewer):
    data=result["change"]
    def identity(raw):
        if raw is None:return None
        if raw["scope"]!=asdict(scope):raise ValueError("Identity scope differs")
        return m.MasterIdentity(scope,raw["kind"],raw["list_id"],raw["edit_sequence"],raw["name"],
            raw["active"],raw["account_type"],raw["sales_mode"])
    change=m.prepare_change(scope,data["kind"],data["operation"],data["ref"],
        requested_by=requester,name=data["name"],email=data["email"],phone=data["phone"],
        account_type=data["account_type"],income_account=identity(data["income_account"]),
        sales_price=data["sales_price"] if data["kind"]=="ItemService" else None,source=identity(data["source"]))
    if asdict(change)!=data or change.digest!=result["digest"]:
        raise ValueError("Frozen master change differs")
    if change.source and not change.source.active:raise ValueError("Inactive source")
    return m.approve(m.submit(change,actor=requester,scope=scope),actor=reviewer,scope=scope)


def verify_primary(change,xml,ref):
    result=qbxml.parse_query(xml,change.kind,ref)
    if result["remaining"] or result["skipped_percent"]:raise ValueError("Incomplete lookup")
    records=result["records"]
    if change.operation=="Add":
        if records or not (result["ok"] or result.get("not_found")):
            raise ValueError("Existing master or failed lookup")
    elif (not result["ok"] or len(records)!=1 or not records[0]["active"]
        or records[0]["list_id"]!=change.source.list_id or records[0]["edit_sequence"]!=change.source.edit_sequence
        or records[0]["name"]!=change.source.name):
        raise ValueError("Master identity or version changed")
    return {"matched":len(records),"read_only":True}


def candidate(change,xml,ref,write_ref,income_xml=None,income_ref=None):
    verify_primary(change,xml,ref)
    raw=exporter.prepare_write(change,scope=change.scope,preflight_xml=xml,preflight_ref=ref,
        write_ref=write_ref,income_xml=income_xml,income_ref=income_ref)
    return {"candidate_digest":hashlib.sha256(raw.encode()).hexdigest(),
        "operation":change.kind+change.operation,"request_ref":write_ref,
        "change_digest":change.digest,"dispatch_enabled":False,"provider_acknowledged":False}

"""Frozen snapshot-based master proposals; no executable write payload.

Service modification is deferred because the identity snapshot lacks
SalesOrPurchase/SalesAndPurchase mode. Live exact identity checks still
required for all kinds; an approval never authorizes dispatch.
"""
from dataclasses import asdict
from . import master_changes as m


def _identity(rows,kind,list_id,scope):
    expected="Item" if kind=="ItemService" else kind
    matches=[r for r in rows if r["kind"]==expected and r["list_id"]==list_id
             and r["active"] is True and (kind!="ItemService" or r["subtype"]=="ItemService")]
    if len(matches)!=1:
        raise ValueError("Select exact active master from the saved snapshot")
    r=matches[0]
    return m.MasterIdentity(scope,kind,r["list_id"],r["edit_sequence"],r["name"],
                            True,r["account_type"])


def prepare(rows,counts,scope,kind,operation,ref,actor,name,source_id="",email="",phone="",account_type="",income_id="",sales_price=""):
    expected="Item" if kind=="ItemService" else kind
    if expected not in counts:
        raise ValueError("Snapshot did not capture selected master type")
    if operation=="Mod" and kind=="ItemService":
        raise ValueError("Service item modification requires verified live pricing mode")
    if operation=="Mod" and not source_id:
        raise ValueError("Select source identity")
    if operation=="Add" and source_id:
        raise ValueError("New master cannot have a source")
    source=_identity(rows,kind,source_id,scope) if source_id else None
    if ":" in name or (source and ":" in source.name):
        raise ValueError("Hierarchical master changes not supported")
    for row in rows:
        if row["kind"]==expected and row["name"].casefold()==name.strip().casefold() and (not source or row["list_id"]!=source.list_id):
            raise ValueError("Name already present in saved snapshot; review duplicate")
    income=_identity(rows,"Account",income_id,scope) if income_id else None
    if kind!="ItemService" and (income_id or sales_price):
        raise ValueError("Only Service Item accepts income account and price")
    change=m.prepare_change(scope,kind,operation,ref,requested_by=actor,name=name,
        email=email,phone=phone,account_type=account_type,income_account=income,
        sales_price=sales_price if kind=="ItemService" else None,source=source)
    return {"change":asdict(change),"digest":change.digest,
            "live_preflight_required":True,"dispatch_enabled":False}

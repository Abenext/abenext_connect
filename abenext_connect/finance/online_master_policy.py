"""Online master proposals; provider-specific identity and no dispatch."""
import re
from decimal import Decimal
from . import online_protocol as q
from .master_changes import _field, _required

ACCOUNT_TYPES=frozenset(("Bank","Accounts Receivable","Other Current Asset","Fixed Asset","Other Asset",
    "Accounts Payable","Credit Card","Other Current Liability","Long Term Liability","Equity",
    "Income","Cost of Goods Sold","Expense","Other Income","Other Expense"))


def identity(rows,kind,selected):
    q.realm(selected)
    matches=[r for r in rows if r["kind"]==kind and r["id"]==selected and r["active"] is True]
    if len(matches)!=1:raise ValueError("Exact active Online master ID required")
    row=matches[0]
    q.realm(row["sync_token"])
    return row


def prepare(rows,counts,kind,operation,name,source_id="",email="",phone="",account_type="",income_id="",sales_price=""):
    entity="Item" if kind=="ItemService" else kind
    if entity not in q.KINDS or entity not in counts or operation not in ("Add","Mod"):
        raise ValueError("Choose a captured master type and Add/Modify")
    name=_required(name,100 if entity in ("Customer","Vendor","Item") else 100)
    if ":" in name:raise ValueError("Hierarchical names not supported")
    source=identity(rows,entity,source_id) if operation=="Mod" else None
    if operation=="Add" and source_id:raise ValueError("Unexpected existing identity")
    if source and (":" in source["name"] or (entity=="Item" and source["type"]!="Service")):
        raise ValueError("Only top-level service items and masters supported")
    for r in rows:
        kinds=("Customer","Vendor") if entity in ("Customer","Vendor") else (entity,)
        if r["kind"] in kinds and r["name"].casefold()==name.casefold() and not (source and r["kind"]==entity and r["id"]==source["id"]):
            raise ValueError("Duplicate name in saved snapshot")
    if entity in ("Customer","Vendor") and not {"Customer","Vendor"}<=set(counts):
        raise ValueError("Capture both Customer and Vendor to check shared display names")
    email,phone=_field(email,100),_field(phone,21)
    if entity not in ("Customer","Vendor") and (email or phone):raise ValueError("Contact fields only for customer/vendor")
    body={"DisplayName" if entity in ("Customer","Vendor") else "Name":name}
    if source:body.update(Id=source["id"],SyncToken=source["sync_token"],sparse=True)
    if email:body["PrimaryEmailAddr"]={"Address":email}
    if phone:body["PrimaryPhone"]={"FreeFormNumber":phone}
    if entity=="Account":
        if operation=="Add":
            if account_type not in ACCOUNT_TYPES:raise ValueError("Select exact Online account type")
            body["AccountType"]=account_type
        elif account_type:raise ValueError("Account type change unsupported")
    elif account_type:raise ValueError("Account type only for Account Add")
    if entity=="Item":
        income=identity(rows,"Account",income_id)
        if income["type"] not in ("Income","Other Income"):raise ValueError("Active income account required")
        if not isinstance(sales_price,str) or not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,2})?",sales_price):
            raise ValueError("Explicit nonnegative service price required")
        body["IncomeAccountRef"]={"value":income["id"]}
        body["UnitPrice"]=format(Decimal(sales_price),".2f")
        if operation=="Add":body["Type"]="Service"
    elif income_id or sales_price:raise ValueError("Income account and price only for service items")
    return {"change":{"kind":kind,"operation":operation,"name":name,"source":source,
                      "entity":entity,"candidate":body},
            "provider":"Online","live_preflight_required":True,"dispatch_enabled":False}

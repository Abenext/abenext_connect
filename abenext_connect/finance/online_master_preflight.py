"""Read-only QBO master validation. No write request or acknowledgement."""
import re
from urllib.parse import urlencode
from . import online_protocol as q


def entity_id(value):
    return q.realm(value)


def verify_identity(record,kind,identity,version=None):
    if not isinstance(record,dict) or record.get("Id")!=identity or record.get("Active") is not True:
        raise ValueError("Missing or inactive Online master")
    token=entity_id(record.get("SyncToken"))
    if version is not None and token!=version:
        raise ValueError("Online master version changed")
    name=q._text(record.get("FullyQualifiedName") or record.get("DisplayName") or record.get("Name"),256)
    return {"kind":kind,"id":identity,"sync_token":token,"name":name,
            "type":record.get("Type") if kind=="Item" else record.get("AccountType") if kind=="Account" else ""}


def read_identity(environment,realm,bearer,kind,identity,version=None):
    if kind not in q.KINDS:raise ValueError("Unsupported master type")
    identity=entity_id(identity)
    data=q._json("GET",q.base(environment,realm)+"/"+kind.lower()+"/"+identity,bearer=bearer)
    return verify_identity(data.get(kind),kind,identity,version)


def name_query(kind,name):
    # Restrict supported names until special-character escaping is verified
    # with an actual provider. No interpolation of arbitrary query fragments.
    if kind not in ("Customer","Vendor","Employee","Account","Item") or not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .,&_()/+-]{0,99}",name):
        raise ValueError("Use safe explicit name for read-only duplicate lookup")
    field="DisplayName" if kind in ("Customer","Vendor","Employee") else "Name"
    return "SELECT * FROM "+kind+" WHERE "+field+" = '"+name+"' AND Active IN (true,false) MAXRESULTS 100"


def check_name(environment,realm,bearer,kind,name):
    data=q._json("GET",q.base(environment,realm)+"/query?"+urlencode({"query":name_query(kind,name)}),bearer=bearer)
    response=data.get("QueryResponse")
    if not isinstance(response,dict):raise ValueError("Missing duplicate lookup response")
    rows=response.get(kind,[])
    if not isinstance(rows,list) or len(rows)>=100:raise ValueError("Incomplete duplicate lookup")
    field="DisplayName" if kind in ("Customer","Vendor","Employee") else "Name"
    ids=[]
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get(field),str) or row[field].casefold()!=name.casefold():
            raise ValueError("Unexpected name lookup result")
        ids.append(entity_id(row.get("Id")))
    if len(ids)!=len(set(ids)):raise ValueError("Duplicate identity in response")
    return ids


def check(change,environment,realm,bearer):
    entity=change["entity"];operation=change["operation"];body=change["candidate"]
    if entity not in q.KINDS or operation not in ("Add","Mod"):
        raise ValueError("Unsupported approved master proposal")
    source=change.get("source")
    observed=None
    if operation=="Mod":
        if not source or source["kind"]!=entity or body.get("Id")!=source["id"] or body.get("SyncToken")!=source["sync_token"]:
            raise ValueError("Approved Online identity differs")
        observed=read_identity(environment,realm,bearer,entity,source["id"],source["sync_token"])
        if observed["name"]!=source["name"] or (entity=="Item" and observed["type"]!="Service"):
            raise ValueError("Provider master changed")
    elif source:raise ValueError("New master has source identity")
    name=change["name"]
    field="DisplayName" if entity in ("Customer","Vendor") else "Name"
    if body.get(field)!=name:raise ValueError("Approved name differs")
    kinds=("Customer","Vendor","Employee") if entity in ("Customer","Vendor") else (entity,)
    for kind in kinds:
        for identity in check_name(environment,realm,bearer,kind,name):
            if not (observed and kind==entity and identity==observed["id"]):
                raise ValueError("Possible live duplicate master name")
    income=None
    if entity=="Item":
        income=read_identity(environment,realm,bearer,"Account",body["IncomeAccountRef"]["value"])
        if income["type"] not in ("Income","Other Income"):
            raise ValueError("Income account changed or unsupported")
    return {"entity":entity,"operation":operation,"source":observed,"income_account":income,
            "name_checks":list(kinds),"dispatch_enabled":False,"provider_acknowledged":False}

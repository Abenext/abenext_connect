"""Conservative one-shot Desktop US service invoice preflight.

Unsupported or missing provider evidence fails closed. No caller-supplied XML.
"""
import re
from xml.etree import ElementTree as ET
from .desktop_probe_protocol import safe_xml
from . import transaction_lookup as lookup,transaction_export as exporter

def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9-]{5,90}",value):raise ValueError("Exact ListID required")
    return value

def _ref(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-f0-9]{32}",value):raise ValueError("Invalid request")
    return value

def query(kind,ref,identity=None,*,bill=False):
    if kind not in ("Preferences","Customer","Vendor","ItemService","Account"):raise ValueError("Unsupported query")
    root=ET.Element("QBXML");block=ET.SubElement(root,"QBXMLMsgsRq",onError="stopOnError")
    req=ET.SubElement(block,kind+"QueryRq",requestID=_ref(ref))
    if identity is not None:
        if kind=="Preferences":raise ValueError("Invalid identity")
        ET.SubElement(req,"ListID").text=_id(identity)
    elif kind=="Account":
        ET.SubElement(req,"AccountType").text="AccountsPayable" if bill else "AccountsReceivable"
    elif kind!="Preferences":raise ValueError("Exact identity required")
    return '<?xml version="1.0"?>\n<?qbxml version="13.0"?>\n'+ET.tostring(root,encoding="unicode")

def response(kind,ref,xml):
    root=safe_xml(xml)
    if root.tag!="QBXML" or len(root)!=1 or root[0].tag!="QBXMLMsgsRs" or len(root[0])!=1:raise ValueError("Invalid response envelope")
    rs=root[0][0]
    if rs.tag!=kind+"QueryRs" or rs.get("requestID")!=ref or rs.get("statusCode")!="0" or rs.get("iteratorRemainingCount","0")!="0" or len(rs)!=1 or rs[0].tag!=kind+"Ret":
        raise ValueError("Exact live preflight evidence required")
    return rs[0]

def preferences(ref,xml):
    row=response("Preferences",ref,xml)
    if (row.findtext("SalesTaxPreferences/IsUsingSalesTax")!="false"
        or row.findtext("MultiCurrencyPreferences/IsMultiCurrencyOn")!="false"
        or row.findtext("AccountingPreferences/IsUsingClassTracking")!="false"):
        raise ValueError("Tax, multicurrency or class tracking not verified disabled")
    # US country is independently checked in each send callback.
    return True

def active(kind,ref,xml,identity):
    row=response(kind,ref,xml)
    if row.findtext("ListID")!=_id(identity) or row.findtext("IsActive")!="true":
        raise ValueError("Active exact master required")
    return row

def customer(ref,xml,identity,*,bill=False):
    row=active("Vendor" if bill else "Customer",ref,xml,identity)
    if row.findtext("CurrencyRef/FullName") not in (None,"","US Dollar","USD"):
        raise ValueError("Customer currency differs")
    return True

def item(ref,xml,identity,*,bill=False):
    row=active("ItemService",ref,xml,identity)
    single=row.find("SalesOrPurchase")
    dual=row.find("SalesAndPurchase")
    if (single is None)==(dual is None):raise ValueError("Unsupported service item")
    account=single.findtext("AccountRef/ListID") if single is not None else dual.findtext(("ExpenseAccountRef" if bill else "IncomeAccountRef")+"/ListID")
    return _id(account)

def income(ref,xml,identity,*,bill=False):
    row=active("Account",ref,xml,identity)
    if row.findtext("AccountType")!=("Expense" if bill else "Income"):raise ValueError("Expected income or expense account required")
    return True

def receivable(ref,xml,*,bill=False):
    row=response("Account",ref,xml)
    if row.findtext("AccountType")!=("AccountsPayable" if bill else "AccountsReceivable") or row.findtext("IsActive")!="true":raise ValueError("Unique active payable or receivable required")
    return _id(row.findtext("ListID"))

def identities(candidate):
    if candidate.get("operation") not in ("InvoiceAdd","BillAdd") or candidate.get("currency")!="USD":
        raise ValueError("Only simple USD service invoice/bill test supported")
    row=safe_xml(candidate["xml"])[0][0][0]
    ids=list(dict.fromkeys(_id(x.findtext("ItemRef/ListID")) for x in row.findall("ItemLineAdd" if candidate["operation"]=="BillAdd" else "InvoiceLineAdd")))
    if not 1<=len(ids)<=5:raise ValueError("One to five distinct service items supported")
    return ids

def duplicate(candidate,ref,xml):
    target={"kind":"Vendor Bill" if candidate["operation"]=="BillAdd" else "Sales Invoice","reference":candidate["reference"],"party":candidate["party"]}
    if not exporter.no_match(lookup.parse(target,xml,ref)):raise ValueError("Possible duplicate")
    return True

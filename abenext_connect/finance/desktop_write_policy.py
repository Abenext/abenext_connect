"""Strict Desktop create/readback contract; no QBWC write route.

A real writer must separately verify company path, home currency, live
master/account defaults and scoped authorization before emitting Add XML.
"""
import hashlib
import re
from decimal import Decimal
from xml.etree import ElementTree as ET
from . import transaction_export as exporter,transaction_review as tx
from .desktop_probe_protocol import safe_xml

def _kind(candidate):
    operation=candidate.get("operation")
    if operation not in ("InvoiceAdd","BillAdd"):raise ValueError("Unsupported transaction")
    return operation[:-3]

def request(candidate,txn_id,ref):
    kind=_kind(candidate)
    if not re.fullmatch(r"[A-Za-z0-9-]{5,90}",txn_id) or not re.fullmatch(r"[a-f0-9]{32}",ref):
        raise ValueError("Exact transaction and request identity required")
    root=ET.Element("QBXML")
    block=ET.SubElement(root,"QBXMLMsgsRq",onError="stopOnError")
    req=ET.SubElement(block,kind+"QueryRq",requestID=ref)
    ET.SubElement(req,"TxnID").text=txn_id
    ET.SubElement(req,"IncludeLineItems").text="true"
    return '<?xml version="1.0"?>\n<?qbxml version="13.0"?>\n'+ET.tostring(root,encoding="unicode")

def verify(candidate,ack,xml,ref,*,verified_currency):
    kind=_kind(candidate)
    if verified_currency!=candidate["currency"]:raise ValueError("Verified currency differs")
    raw=candidate["xml"]
    if hashlib.sha256(raw.encode()).hexdigest()!=candidate["xml_digest"]:raise ValueError("Candidate checksum differs")
    body=safe_xml(raw)[0][0][0]
    if body.tag!=kind+"Add":raise ValueError("Candidate type differs")
    root=safe_xml(xml)
    if root.tag!="QBXML" or len(root)!=1 or root[0].tag!="QBXMLMsgsRs" or len(root[0])!=1:raise ValueError("Invalid read-back envelope")
    rs=root[0][0]
    if rs.tag!=kind+"QueryRs" or rs.get("requestID")!=ref or rs.get("statusCode")!="0" or len(rs)!=1 or rs.get("iteratorRemainingCount","0")!="0":
        raise ValueError("Read-back not confirmed")
    row=rs[0]
    party="CustomerRef" if kind=="Invoice" else "VendorRef"
    total="Subtotal" if kind=="Invoice" else "AmountDue"
    if (row.tag!=kind+"Ret" or row.findtext("TxnID")!=ack["txn_id"] or row.findtext("EditSequence")!=ack["edit_sequence"]
        or row.findtext(party+"/ListID")!=candidate["party"] or row.findtext("RefNumber")!=candidate["reference"]
        or row.findtext("TxnDate")!=candidate["date"] or tx._money(row.findtext(total))!=Decimal(candidate["total"])):
        raise ValueError("Read-back identity or amount differs")
    due=body.findtext("DueDate")
    if due and row.findtext("DueDate")!=due:raise ValueError("Due date differs")
    if kind=="Invoice" and tx._money(row.findtext("SalesTaxTotal","0"))!=Decimal("0.00"):raise ValueError("Unexpected tax")
    # CurrencyRef may be absent in single-currency Desktop files. The caller
    # must independently verify the company currency before using this proof.
    currency=row.findtext("CurrencyRef/FullName")
    if currency and currency!=verified_currency:raise ValueError("Unexpected currency")
    if row.findtext("ExchangeRate") not in (None,"","1","1.0","1.00"):raise ValueError("Unsupported exchange rate")
    expected_tag="InvoiceLineAdd" if kind=="Invoice" else "ItemLineAdd"
    actual_tag="InvoiceLineRet" if kind=="Invoice" else "ItemLineRet"
    rate="Rate" if kind=="Invoice" else "Cost"
    expected=body.findall(expected_tag)
    actual=row.findall(actual_tag)
    if len(expected)!=candidate["line_count"] or len(actual)!=len(expected):
        raise ValueError("Read-back line count differs")
    if any(child.tag.endswith(("LineRet","LineGroupRet")) and child.tag!=actual_tag for child in row):
        raise ValueError("Unexpected accounting line")
    seen=set()
    for a,b in zip(actual,expected):
        line_id=a.findtext("TxnLineID")
        if not line_id or line_id in seen:raise ValueError("Missing or duplicate line identity")
        seen.add(line_id)
        if a.findtext("ItemRef/ListID")!=b.findtext("ItemRef/ListID") or any(tx._money(a.findtext(k))!=tx._money(b.findtext(k)) for k in ("Quantity",rate,"Amount")):
            raise ValueError("Read-back service line differs")
    return {"txn_id":ack["txn_id"],"edit_sequence":ack["edit_sequence"],"verified":True}

def inspect(candidate,ack_xml,readback_xml,ref,*,verified_currency):
    ack=exporter.inspect_acknowledgement(ack_xml,candidate)
    return verify(candidate,ack,readback_xml,ref,verified_currency=verified_currency)

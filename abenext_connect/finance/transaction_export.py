"""Dry-run construction of simple Desktop InvoiceAdd/BillAdd candidates.

Never send XML from this module. The review is not posting authorization;
tax, home currency, account defaults, live master checks and a commercial
entitlement must be verified independently before any future dispatch.
"""
from datetime import date
from decimal import Decimal
import hashlib
import re
from xml.etree import ElementTree as ET
from . import transaction_review as tx
from . import transaction_lookup as lookup
from .desktop_probe_protocol import safe_xml


def prepare(payload, configuration, source_digest, requester, ref):
    if not re.fullmatch(r"[a-f0-9]{32}",ref):
        raise ValueError("Invalid export request reference")
    selection=lookup.target(payload)
    fields=payload["fields"]
    if fields["Tax"] not in ("","0","0.0","0.00"):
        raise ValueError("Taxed transactions require separate validation")
    lines=[]
    for row in payload["rows"]:
        item=row["QuickBooks Item/Account"]
        if not re.fullmatch(r"[A-Za-z0-9-]{5,90}",item):
            raise ValueError("Exact item ListID required")
        lines.append({"item_id":item,"quantity":row["Quantity"],
                      "rate":row["Rate"],"amount":row["Amount"]})
    review=tx.prepare(mapping=configuration,source_digest=source_digest,
                      kind=selection["kind"],party_id=selection["party"],
                      reference=selection["reference"],posting_date=fields["Date"],
                      currency=fields["Currency"],lines=lines,total=fields["Total"],
                      requested_by=requester)
    if fields["Subtotal"] and tx._money(fields["Subtotal"])!=Decimal(review.total):
        raise ValueError("Subtotal mismatch")
    due=fields["Due Date"]
    if due and (date.fromisoformat(due).isoformat()!=due or due<review.posting_date):
        raise ValueError("Invalid due date")
    kind,party_tag=lookup.KINDS[review.kind]
    operation=kind+"Add"
    root=ET.Element("QBXML")
    block=ET.SubElement(root,"QBXMLMsgsRq",onError="stopOnError")
    req=ET.SubElement(block,operation+"Rq",requestID=ref)
    obj=ET.SubElement(req,operation)
    ET.SubElement(ET.SubElement(obj,party_tag),"ListID").text=review.party_id
    ET.SubElement(obj,"TxnDate").text=review.posting_date
    ET.SubElement(obj,"RefNumber").text=review.reference
    if due:
        ET.SubElement(obj,"DueDate").text=due
    for item,qty,rate,amount in review.lines:
        line=ET.SubElement(obj,"InvoiceLineAdd" if kind=="Invoice" else "ItemLineAdd")
        ET.SubElement(ET.SubElement(line,"ItemRef"),"ListID").text=item
        ET.SubElement(line,"Quantity").text=qty
        ET.SubElement(line,"Rate" if kind=="Invoice" else "Cost").text=rate
        ET.SubElement(line,"Amount").text=amount
    xml='<?xml version="1.0"?>\n<?qbxml version="13.0"?>\n'+ET.tostring(root,encoding="unicode")
    return {"request_ref":ref,"operation":operation,"xml":xml,
            "xml_digest":hashlib.sha256(xml.encode()).hexdigest(),
            "transaction_digest":review.digest,"total":review.total,
            "currency":review.currency,"reference":review.reference,
            "party":review.party_id,"date":review.posting_date,
            "line_count":len(review.lines),"dispatch_enabled":False,
            "blockers":["Commercial entitlement and separate write authorization are not configured.",
                        "Live party/item/account, tax defaults and home currency have not been verified.",
                        "QBXML candidate must be tested with a separate backed-up test company."]}


def inspect_acknowledgement(xml, candidate):
    """Offline parser only: unexpected responses mean unknown outcome.

    Not a reconciliation or retry signal. Exact identity and amount evidence
    still needs independently verified company scope and durable dispatch.
    """
    root=safe_xml(xml)
    if root.tag!="QBXML" or len(root)!=1 or root[0].tag!="QBXMLMsgsRs" or len(root[0])!=1:
        raise ValueError("Unknown outcome: unexpected envelope")
    rs=root[0][0]
    operation=candidate["operation"]
    if operation not in ("InvoiceAdd","BillAdd") or rs.tag!=operation+"Rs" or rs.get("requestID")!=candidate["request_ref"]:
        raise ValueError("Unknown outcome: unmatched response")
    if rs.get("statusCode")!="0" or len(rs)!=1:
        raise ValueError("Unknown outcome: unsuccessful or ambiguous acknowledgement")
    obj=rs[0]
    kind=operation[:-3]
    if obj.tag!=kind+"Ret":
        raise ValueError("Unknown outcome: unexpected transaction")
    party="CustomerRef" if kind=="Invoice" else "VendorRef"
    amount_tag="Subtotal" if kind=="Invoice" else "AmountDue"
    txn=obj.findtext("TxnID") or ""
    edit=obj.findtext("EditSequence") or ""
    if (not re.fullmatch(r"[A-Za-z0-9-]{5,90}",txn)
            or not re.fullmatch(r"[A-Za-z0-9-]{3,80}",edit)
            or obj.findtext(party+"/ListID")!=candidate["party"]
            or obj.findtext("RefNumber")!=candidate["reference"]
            or obj.findtext("TxnDate")!=candidate["date"]
            or tx._money(obj.findtext(amount_tag))!=Decimal(candidate["total"])):
        raise ValueError("Unknown outcome: acknowledgement identity or amount differs")
    if kind=="Invoice" and tx._money(obj.findtext("SalesTaxTotal","0"))!=Decimal("0.00"):
        raise ValueError("Unknown outcome: provider calculated tax")
    return {"txn_id":txn,"edit_sequence":edit,"reference":candidate["reference"],
            "amount":candidate["total"],"requires_reconciliation":True}


def no_match(result):
    return (isinstance(result,dict) and result.get("outcome")=="No match reported"
            and result.get("matches")==[] and type(result.get("other_party_count")) is int
            and result["other_party_count"]==0 and result.get("posting_enabled") is False)

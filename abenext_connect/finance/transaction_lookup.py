"""Read-only exact reference queries; never authorizes a provider write."""
from datetime import date
from xml.etree import ElementTree as ET
import re
from .desktop_probe_protocol import safe_xml

KINDS={"Sales Invoice":("Invoice","CustomerRef"),"Vendor Bill":("Bill","VendorRef")}


def target(payload):
    kind=payload["kind"]
    if kind not in KINDS:
        raise ValueError("Invoice/Bill lookup only")
    ref,party=payload["fields"]["Reference"],payload["fields"]["Party"]
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,10}",ref):
        raise ValueError("Reference must be 1–11 simple characters")
    if not re.fullmatch(r"[A-Za-z0-9-]{5,90}",party):
        raise ValueError("Exact party ListID required")
    return {"kind":kind,"reference":ref,"party":party}


def query(selection, ref):
    selection=target({"kind":selection["kind"],"fields":{"Reference":selection["reference"],"Party":selection["party"]}})
    if not re.fullmatch(r"[a-f0-9]{32}",ref):
        raise ValueError("Invalid request reference")
    kind,party=KINDS[selection["kind"]]
    root=ET.Element("QBXML")
    block=ET.SubElement(root,"QBXMLMsgsRq",onError="stopOnError")
    req=ET.SubElement(block,kind+"QueryRq",requestID=ref)
    ET.SubElement(req,"RefNumber").text=selection["reference"]
    ET.SubElement(req,"IncludeLineItems").text="false"
    for field in ("TxnID",party,"RefNumber","TxnDate"):
        ET.SubElement(req,"IncludeRetElement").text=field
    return '<?xml version="1.0"?>\n<?qbxml version="13.0"?>\n'+ET.tostring(root,encoding="unicode")


def parse(selection, xml, ref):
    kind,party_tag=KINDS[selection["kind"]]
    root=safe_xml(xml)
    if root.tag!="QBXML" or len(root)!=1 or root[0].tag!="QBXMLMsgsRs" or len(root[0])!=1:
        raise ValueError("Unexpected response envelope")
    rs=root[0][0]
    if rs.tag!=kind+"QueryRs" or rs.get("requestID")!=ref:
        raise ValueError("Mismatched transaction response")
    if rs.get("iteratorRemainingCount","0")!="0" or len(rs)>100:
        raise ValueError("Incomplete or oversized lookup")
    code=rs.get("statusCode")
    if code=="500" and not len(rs):
        return {"outcome":"No match reported","matches":[],"other_party_count":0,"posting_enabled":False}
    if code!="0":
        raise ValueError("Provider lookup did not succeed")
    matches,other,seen=[],0,set()
    for row in rs:
        if row.tag!=kind+"Ret":
            raise ValueError("Unexpected transaction type")
        txn=row.findtext("TxnID") or ""
        party=row.findtext(party_tag+"/ListID") or ""
        number=row.findtext("RefNumber") or ""
        when=row.findtext("TxnDate") or ""
        if (not re.fullmatch(r"[A-Za-z0-9-]{5,90}",txn) or txn in seen
                or not re.fullmatch(r"[A-Za-z0-9-]{5,90}",party)
                or number.casefold()!=selection["reference"].casefold()
                or date.fromisoformat(when).isoformat()!=when):
            raise ValueError("Incomplete or unexpected transaction identity")
        seen.add(txn)
        if party==selection["party"]:
            matches.append({"txn_id":txn,"reference":number,"date":when})
        else:
            other+=1
    outcome="Existing transaction found" if matches else ("Reference used by another party" if other else "No match reported")
    return {"outcome":outcome,"matches":matches,"other_party_count":other,"posting_enabled":False}

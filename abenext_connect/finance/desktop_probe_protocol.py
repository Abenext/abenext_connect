"""Read-only QBWC diagnostic protocol. No provider writes."""
import re
from urllib.parse import urlsplit
from uuid import UUID
from xml.etree import ElementTree as ET

NS = "http://developer.intuit.com/"
SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
SOAP12 = "http://www.w3.org/2003/05/soap-envelope"
MAX_XML = 1024 * 1024
OPERATIONS = {
    "serverVersion": (), "clientVersion": ("strVersion",),
    "authenticate": ("strUserName", "strPassword"),
    "sendRequestXML": ("ticket", "strHCPResponse", "strCompanyFileName",
                       "qbXMLCountry", "qbXMLMajorVers", "qbXMLMinorVers"),
    "receiveResponseXML": ("ticket", "response", "hresult", "message"),
    "getLastError": ("ticket",), "closeConnection": ("ticket",),
    "connectionError": ("ticket", "hresult", "message"),
}


def tag(ns, name):
    return f"{{{ns}}}{name}"


def safe_xml(raw):
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_XML:
        raise ValueError("Invalid XML size")
    # Only UTF-8 accepted: no UTF-16 encoding tricks around DTD rejection.
    text = raw.decode("utf-8")
    if "\x00" in text or re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I):
        raise ValueError("Unsafe XML")
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("Invalid XML") from exc


def parse_soap(raw):
    root = safe_xml(raw)
    ns = next((n for n in (SOAP, SOAP12) if root.tag == tag(n, "Envelope")), None)
    if not ns:
        raise ValueError("Invalid SOAP envelope")
    bodies = root.findall(tag(ns, "Body"))
    if len(bodies) != 1 or len(bodies[0]) != 1:
        raise ValueError("Invalid SOAP body")
    op = bodies[0][0]
    name = next((n for n in OPERATIONS if op.tag == tag(NS, n)), None)
    if not name:
        raise ValueError("Unsupported operation")
    params = {}
    for child in op:
        key = next((p for p in OPERATIONS[name] if child.tag == tag(NS, p)), None)
        if not key or key in params or len(child):
            raise ValueError("Invalid SOAP parameter")
        params[key] = child.text or ""
    if name == "serverVersion" and not params:
        return ns, name, params
    if set(params) != set(OPERATIONS[name]):
        raise ValueError("Missing SOAP parameter")
    return ns, name, params


def soap_response(ns, operation, value):
    root = ET.Element(tag(ns, "Envelope"))
    body = ET.SubElement(root, tag(ns, "Body"))
    node = ET.SubElement(body, tag(NS, operation + "Response"))
    result = ET.SubElement(node, tag(NS, operation + "Result"))
    if isinstance(value, (tuple, list)):
        for entry in value:
            ET.SubElement(result, tag(NS, "string")).text = str(entry)
    else:
        result.text = str(value)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def qwc(base_url, username, owner_id, file_id, app_name, *, interval_minutes=None, registration_write=False):
    # QBWC itself must stamp FileID metadata during initial registration.
    # This flag changes the QuickBooks permission request, not SOAP capabilities.
    if type(registration_write) is not bool:
        raise ValueError("Invalid registration permission")
    url = urlsplit(base_url)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment or url.path not in ("", "/"):
        raise ValueError("HTTPS site origin required")
    origin = base_url.rstrip("/")
    root = ET.Element("QBWCXML")
    fields = {
        "AppName": app_name, "AppID": "",
        "AppURL": origin + "/api/method/abenext_connect.finance.desktop_probe.soap",
        "AppDescription": "Abenext Connect read-only company diagnostic",
        "AppSupport": origin + "/connect-quickbooks",
        "UserName": username,
        "OwnerID": "{" + str(UUID(str(owner_id))).upper() + "}",
        "FileID": "{" + str(UUID(str(file_id))).upper() + "}",
        "QBType": "QBFS", "IsReadOnly": "false" if registration_write else "true",
    }
    for key, val in fields.items():
        ET.SubElement(root, key).text = val
    if interval_minutes is not None:
        if type(interval_minutes) is not int or interval_minutes not in (15, 30, 60):
            raise ValueError("Unsupported scheduled test interval")
        ET.SubElement(ET.SubElement(root, "Scheduler"), "RunEveryNMinutes").text = str(interval_minutes)
    return ET.tostring(root, encoding="unicode", xml_declaration=True)


def require_query_only(xml):
    """Defense in depth for outgoing diagnostic QBXML, not registration metadata."""
    if not xml:
        return xml
    root = safe_xml(xml)
    if root.tag != "QBXML" or len(root) != 1 or root[0].tag != "QBXMLMsgsRq" or not len(root[0]):
        raise ValueError("Invalid diagnostic query envelope")
    for request in root[0]:
        if not re.fullmatch(r"[A-Za-z]+QueryRq", request.tag):
            raise ValueError("Only QuickBooks queries are allowed")
    return xml


def company_query(ref, major, minor):
    if not re.fullmatch(r"[a-f0-9]{32}", ref):
        raise ValueError("Invalid diagnostic reference")
    if not re.fullmatch(r"[0-9]{1,2}", major) or not re.fullmatch(r"[0-9]{1,2}", minor):
        raise ValueError("Invalid QBXML version")
    if int(major) < 6:
        raise ValueError("Unsupported QBXML version")
    # A fixed widely supported version, no caller-defined query body.
    return ('<?xml version="1.0"?>\n<?qbxml version="6.0"?>\n'
            '<QBXML><QBXMLMsgsRq onError="stopOnError">'
            f'<CompanyQueryRq requestID="{ref}"/>'
            '</QBXMLMsgsRq></QBXML>')


def company_matches(xml, ref, expected):
    root = safe_xml(xml)
    if root.tag != "QBXML" or len(root) != 1 or root[0].tag != "QBXMLMsgsRs":
        raise ValueError("Invalid company response envelope")
    block = root[0]
    if len(block) != 1 or block[0].tag != "CompanyQueryRs":
        raise ValueError("Invalid company response operation")
    rs = block[0]
    if rs.get("requestID") != ref or rs.get("statusCode") != "0" or len(rs) != 1 or rs[0].tag != "CompanyRet":
        raise ValueError("Company query did not succeed")
    actual = (rs[0].findtext("CompanyName") or "").strip()
    if not actual:
        raise ValueError("Missing QuickBooks company name")
    return actual.casefold() == expected.strip().casefold()


def site_origin(configured, site):
    """Resolve an HTTPS origin from trusted server configuration or site name."""
    if configured:
        if not isinstance(configured, str):
            raise ValueError("Invalid configured site origin")
        origin = configured.rstrip("/")
    else:
        if not isinstance(site, str) or not re.fullmatch(
            r"(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,63}", site
        ):
            raise ValueError("Configure the site's canonical HTTPS host_name")
        origin = "https://" + site.lower()
    url = urlsplit(origin)
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or url.path or url.query or url.fragment or any(c.isspace() for c in origin)):
        raise ValueError("Configure the site's canonical HTTPS host_name")
    return origin


# Historical bank candidates; not a complete bank register.
BANK_MOVEMENTS={
    "Check":("AccountRef","Amount",-1),
    "Deposit":("DepositToAccountRef","DepositTotal",1),
    "BillPaymentCheck":("BankAccountRef","Amount",-1),
    "ReceivePayment":("DepositToAccountRef","TotalAmount",1),
}
BANK_ENTITIES=tuple(BANK_MOVEMENTS)
BANK_LIMIT=100


def bank_query(entity, ref, start, end):
    from datetime import date
    if entity not in BANK_ENTITIES or not re.fullmatch(r"[a-f0-9]{32}",ref):
        raise ValueError("Invalid bank query")
    first,last=date.fromisoformat(start),date.fromisoformat(end)
    if first.isoformat()!=start or last.isoformat()!=end or not 0<=(last-first).days<=92:
        raise ValueError("Choose a period up to 93 days")
    root=ET.Element("QBXML")
    block=ET.SubElement(root,"QBXMLMsgsRq",onError="stopOnError")
    req=ET.SubElement(block,entity+"QueryRq",requestID=ref)
    ET.SubElement(req,"MaxReturned").text=str(BANK_LIMIT)
    period=ET.SubElement(req,"TxnDateRangeFilter")
    ET.SubElement(period,"FromTxnDate").text=start
    ET.SubElement(period,"ToTxnDate").text=end
    account_tag,amount_tag,_=BANK_MOVEMENTS[entity]
    fields=("TxnID","TxnDate","CurrencyRef","Memo",account_tag,amount_tag)
    if entity!="Deposit":
        fields+=("RefNumber","ExchangeRate")
    for field in fields:
        ET.SubElement(req,"IncludeRetElement").text=field
    return require_query_only('<?xml version="1.0"?>\n<?qbxml version="13.0"?>\n'+ET.tostring(root,encoding="unicode"))


def bank_response(xml, entity, ref, account, currency, start, end):
    from .statement_reconcile import money, iso
    bank_query(entity,ref,start,end)
    if not re.fullmatch(r"[A-Za-z0-9-]{5,90}",account) or not re.fullmatch(r"[A-Z]{3}",currency):
        raise ValueError("Exact account and currency required")
    root=safe_xml(xml)
    if root.tag!="QBXML" or len(root)!=1 or root[0].tag!="QBXMLMsgsRs" or len(root[0])!=1:
        raise ValueError("Invalid bank response")
    rs=root[0][0]
    if rs.tag!=entity+"QueryRs" or rs.get("requestID")!=ref or rs.get("iteratorRemainingCount","0")!="0" or len(rs)>=BANK_LIMIT:
        raise ValueError("Incomplete or mismatched bank response")
    # Date-range queries return 1 for no records; 500 does not establish completeness.
    if rs.get("statusCode")=="1" and not len(rs):
        return {"rows":[],"excluded_currency":0,"excluded_zero":0}
    if rs.get("statusCode")!="0":
        raise ValueError("Bank query failed")
    names={"USD":"US Dollar","CAD":"Canadian Dollar","GBP":"British Pound","EUR":"Euro","AUD":"Australian Dollar","PKR":"Pakistan Rupee"}
    rows,seen=[],set()
    excluded_currency=excluded_zero=0
    account_tag,amount_tag,sign=BANK_MOVEMENTS[entity]
    for item in rs:
        if item.tag!=entity+"Ret":
            raise ValueError("Unexpected bank record")
        txn=item.findtext("TxnID") or ""
        when=iso(item.findtext("TxnDate") or "")
        acct=item.findtext(account_tag+"/ListID") or ""
        if not re.fullmatch(r"[A-Za-z0-9-]{5,90}",txn) or txn in seen or not start<=when<=end or not re.fullmatch(r"[A-Za-z0-9-]{5,90}",acct):
            raise ValueError("Invalid bank record identity")
        seen.add(txn)
        if acct!=account:
            continue
        ccy=item.findtext("CurrencyRef/FullName") or ""
        rate=item.findtext("ExchangeRate") or ""
        if ccy not in (currency,names.get(currency,currency)) or (rate and not re.fullmatch(r"1(?:\.0{1,12})?",rate)):
            excluded_currency+=1
            continue
        value=money(item.findtext(amount_tag) or "",signed=True)
        if value<=0:
            excluded_zero+=1
            continue
        reference=item.findtext("RefNumber") or ""
        description=item.findtext("Memo") or ""
        if len(reference)>140 or len(description)>256 or any(ord(ch)<32 or ord(ch)==127 for ch in reference+description):
            raise ValueError("Invalid bank reference or memo")
        rows.append({"txn_id":entity+":"+txn,"date":when,"reference":reference,"description":description,"amount":str(sign*value)})
    return {"rows":rows,"excluded_currency":excluded_currency,"excluded_zero":excluded_zero}

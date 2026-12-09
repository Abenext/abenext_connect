"""Internal QBXML master protocol, adapted from legacy master2way/core.py.

No database, network, credentials or posting. Company authentication and
entitlements must be checked by the future transport before use.
"""
from decimal import Decimal, InvalidOperation
import re
from xml.etree import ElementTree as ET

KINDS = frozenset(("Customer", "Vendor", "Account", "ItemService"))
MAX_XML = 8 * 1024 * 1024


def _match(value, pattern, label):
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise ValueError("Invalid " + label)
    return value


def _validate(kind, ref):
    if kind not in KINDS:
        raise ValueError("Unsupported master type")
    _match(ref, r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", "request reference")


def _name(value, kind):
    limit = 31 if kind == "ItemService" else 41
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit:
        raise ValueError("Invalid master name")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Control characters forbidden")
    return value.strip()


def query(kind, ref, *, list_id=None, full_name=None, iterator=None,
          iterator_id=None, limit=100):
    """Build exactly one bounded read or identity query, never Add/Mod."""
    _validate(kind, ref)
    if sum(x is not None for x in (list_id, full_name, iterator)) != 1:
        raise ValueError("Choose exactly one query mode")
    root = ET.Element("QBXML")
    block = ET.SubElement(root, "QBXMLMsgsRq", onError="stopOnError")
    req = ET.SubElement(block, kind + "QueryRq", requestID=ref)
    if iterator is not None:
        if iterator not in ("Start", "Continue"):
            raise ValueError("Invalid iterator mode")
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("Page limit must be 1-100")
        # AccountQuery supports MaxReturned but not iterator attributes.
        # A bounded first-page preview is not a complete account snapshot.
        if kind == "Account":
            if iterator != "Start" or iterator_id is not None:
                raise ValueError("AccountQuery does not support continuation")
        else:
            req.set("iterator", iterator)
        if iterator == "Continue":
            req.set("iteratorID", _match(iterator_id, r"[0-9A-Za-z{}-]{4,160}", "iterator ID"))
        elif iterator_id is not None:
            raise ValueError("Unexpected iterator ID")
        ET.SubElement(req, "MaxReturned").text = str(limit)
    else:
        if iterator_id is not None:
            raise ValueError("Unexpected iterator ID")
        if list_id is not None:
            ET.SubElement(req, "ListID").text = _match(list_id, r"[A-Za-z0-9-]{5,90}", "ListID")
        else:
            ET.SubElement(req, "FullName").text = _name(full_name, kind)
    return '<?xml version="1.0"?>\n<?qbxml version="13.0"?>\n' + ET.tostring(root, encoding="unicode")


def _text(node, tag):
    if node is None:
        return ""
    return (node.findtext(tag, default="") or "").strip()


def _record(obj):
    row = {
        "list_id": _text(obj, "ListID"),
        "edit_sequence": _text(obj, "EditSequence"),
        "name": _text(obj, "FullName") or _text(obj, "Name"),
        "active": _text(obj, "IsActive").lower() != "false",
    }
    if not row["list_id"] or not row["name"]:
        raise ValueError("Incomplete QB master identity")
    return row


def _service(obj, row):
    sales, both = obj.find("SalesOrPurchase"), obj.find("SalesAndPurchase")
    if sales is not None and both is not None:
        raise ValueError("Ambiguous service pricing")
    if sales is not None and sales.find("PricePercent") is not None:
        return None
    if not row["edit_sequence"]:
        raise ValueError("Missing Service Item EditSequence")
    raw = _text(sales, "Price") if sales is not None else _text(both, "SalesPrice")
    try:
        price = Decimal(raw or "0")
    except InvalidOperation as exc:
        raise ValueError("Invalid service price") from exc
    if not price.is_finite() or not 0 <= price <= Decimal("99999999.99"):
        raise ValueError("Unsupported service price")
    account = sales.find("AccountRef") if sales is not None else (
        both.find("IncomeAccountRef") if both is not None else None
    )
    return dict(row, item_type="Service", sales_price=str(price),
                income_account=_text(account, "FullName"),
                sales_mode="SalesOrPurchase" if sales is not None else
                "SalesAndPurchase" if both is not None else "")


def parse_response(xml, kind, ref, *, operation="Query"):
    """Accept a single matching QB response; never apply records."""
    if operation not in ("Query", "Add", "Mod"):
        raise ValueError("Unsupported response operation")
    _validate(kind, ref)
    if not isinstance(xml, str) or not xml or len(xml) > MAX_XML:
        raise ValueError("Missing or oversized QB response")
    body = xml.encode("utf-8")
    if len(body) > MAX_XML or b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
        raise ValueError("Unsafe QB response")
    try:
        root = ET.fromstring(body)
    except ET.ParseError as exc:
        raise ValueError("Malformed QB response") from exc
    if root.tag != "QBXML" or len(root) != 1 or root[0].tag != "QBXMLMsgsRs":
        raise ValueError("Unexpected QB response envelope")
    block = root[0]
    if len(block) != 1 or block[0].tag != kind + operation + "Rs" or block[0].get("requestID") != ref:
        raise ValueError("Mismatched QB operation or reference")
    rs = block[0]
    code = _match(rs.get("statusCode"), r"[0-9]{1,8}", "status code")
    remaining = int(_match(rs.get("iteratorRemainingCount", "0"), r"[0-9]{1,10}", "remaining count"))
    iterator_id = rs.get("iteratorID", "")
    if remaining and not iterator_id:
        raise ValueError("Missing continuation iterator")
    if iterator_id:
        _match(iterator_id, r"[0-9A-Za-z{}-]{4,160}", "iterator ID")
    records, seen, skipped = [], set(), 0
    ok = code in ("0", "1") if operation == "Query" else code == "0"
    # QBWC can return 500 for an exact lookup that finds no match.
    # Only an explicitly correlated empty result may be treated as not found.
    if operation == "Query" and code == "500" and len(rs) == 0 and remaining == 0:
        return {"ok": False, "not_found": True, "code": code, "records": [],
                "remaining": 0, "iterator_id": "", "skipped_percent": 0}
    if ok:
        for obj in rs:
            if obj.tag != kind + "Ret":
                raise ValueError("Unexpected master record type")
            row = _record(obj)
            if row["list_id"] in seen:
                raise ValueError("Duplicate master identity in response")
            seen.add(row["list_id"])
            if kind == "ItemService":
                row = _service(obj, row)
                if row is None:
                    skipped += 1
                    continue
            else:
                row.update(email=_text(obj, "Email"), phone=_text(obj, "Phone"),
                           account_type=_text(obj, "AccountType"))
            records.append(row)
    if operation != "Query" and ok and (len(records) != 1 or skipped or remaining or not records[0]["edit_sequence"]):
        raise ValueError("Ambiguous master write acknowledgement")
    return {"ok": ok, "not_found": False, "code": code,
            "severity": rs.get("statusSeverity", ""), "records": records,
            "remaining": remaining, "iterator_id": iterator_id,
            "skipped_percent": skipped}


def parse_query(xml, kind, ref):
    return parse_response(xml, kind, ref)

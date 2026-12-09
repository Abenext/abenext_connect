"""Bounded, paginated master snapshot reader. No provider writes.

QuickBooks AccountQuery is kept non-iterated for compatibility. ItemQuery
returns mixed Item*Ret records, not just Service. Imported fields are identity
metadata, not complete transaction or inventory data. No inferred deletions.
"""
from collections import Counter
import hashlib
import json
import re
from xml.etree import ElementTree as ET

from .desktop_probe_protocol import safe_xml

KINDS = ("Customer", "Vendor", "Account", "Item")
ITEM_TYPES = frozenset((
    "ItemService", "ItemNonInventory", "ItemOtherCharge", "ItemInventory",
    "ItemInventoryAssembly", "ItemFixedAsset", "ItemSubtotal", "ItemDiscount",
    "ItemPayment", "ItemSalesTax", "ItemSalesTaxGroup", "ItemGroup",
))
PAGE_SIZE = 50
MAX_ROWS = 2000
MAX_PAGES = 100
MAX_BYTES = 2 * 1024 * 1024


def new_state(selected):
    if not selected or any(kind not in KINDS for kind in selected) or len(set(selected)) != len(selected):
        raise ValueError("Invalid master selection")
    return {"kinds": list(selected), "index": 0, "iterator": "", "remaining": None,
            "pages": 0, "rows": [], "seen": [], "done": False}


def _text(node, key, limit, required=False):
    value = (node.findtext(key) or "").strip()
    if (required and not value) or len(value) > limit or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Invalid master response field")
    return value


def _request_ref(ref):
    if not isinstance(ref, str) or not re.fullmatch(r"[a-f0-9]{32}", ref):
        raise ValueError("Invalid request reference")


def request(state, ref):
    _request_ref(ref)
    if state["done"] or state["pages"] >= MAX_PAGES:
        raise ValueError("Snapshot limit reached")
    kind = state["kinds"][state["index"]]
    root = ET.Element("QBXML")
    block = ET.SubElement(root, "QBXMLMsgsRq", onError="stopOnError")
    query = ET.SubElement(block, kind+"QueryRq", requestID=ref)
    if kind != "Account":
        iterator = state["iterator"]
        query.set("iterator", "Continue" if iterator else "Start")
        if iterator:
            query.set("iteratorID", iterator)
        ET.SubElement(query, "MaxReturned").text = str(PAGE_SIZE)
    if not state["iterator"]:
        ET.SubElement(query, "ActiveStatus").text = "All"
    # Include only the minimal identity metadata; no addresses, card data,
    # balances, private notes or arbitrary query fields.
    for name in ("ListID", "EditSequence", "Name", "FullName", "IsActive"):
        ET.SubElement(query, "IncludeRetElement").text = name
    if kind == "Account":
        ET.SubElement(query, "IncludeRetElement").text = "AccountType"
    if kind == "Item":
        for name in ("SalesOrPurchase","SalesAndPurchase"):
            ET.SubElement(query,"IncludeRetElement").text=name
    return '<?xml version="1.0"?>\n<?qbxml version="13.0"?>\n' + ET.tostring(root, encoding="unicode")


def consume(state, xml, ref):
    _request_ref(ref)
    if state["done"] or state["pages"] >= MAX_PAGES:
        raise ValueError("Snapshot limit reached")
    kind = state["kinds"][state["index"]]
    root = safe_xml(xml)
    if root.tag != "QBXML" or len(root) != 1 or root[0].tag != "QBXMLMsgsRs" or len(root[0]) != 1:
        raise ValueError("Unexpected response envelope")
    rs = root[0][0]
    if rs.tag != kind+"QueryRs" or rs.get("requestID") != ref:
        raise ValueError("Unexpected response operation")
    code = rs.get("statusCode")
    if code not in ("0", "1") or (code == "1" and len(rs)):
        raise ValueError("Master query did not succeed")
    remaining_text = rs.get("iteratorRemainingCount", "0" if kind == "Account" or code == "1" else None)
    if not isinstance(remaining_text, str) or not re.fullmatch(r"[0-9]{1,9}", remaining_text):
        raise ValueError("Missing or invalid iterator count")
    remaining = int(remaining_text)
    iterator = rs.get("iteratorID", "")
    if remaining and not re.fullmatch(r"[A-Za-z0-9{}-]{4,160}", iterator):
        raise ValueError("Missing continuation identifier")
    if kind == "Account" and remaining:
        raise ValueError("Unexpected Account iterator")
    if state["iterator"] and remaining and iterator != state["iterator"]:
        raise ValueError("Iterator identity changed")
    if state["remaining"] is not None and remaining >= state["remaining"]:
        raise ValueError("Iterator made no progress")
    if kind != "Account" and len(rs) > PAGE_SIZE:
        raise ValueError("Provider exceeded page limit")
    if len(state["rows"]) + len(rs) + remaining > MAX_ROWS:
        raise ValueError("Snapshot exceeds 2000-record diagnostic limit")
    seen = set(state["seen"])
    rows = []
    for obj in rs:
        subtype = obj.tag[:-3] if obj.tag.endswith("Ret") else ""
        if (kind == "Item" and subtype not in ITEM_TYPES) or (kind != "Item" and subtype != kind):
            raise ValueError("Unsupported returned master type")
        list_id = _text(obj, "ListID", 90, True)
        edit = _text(obj, "EditSequence", 80, True)
        if not re.fullmatch(r"[A-Za-z0-9-]{5,90}", list_id) or not re.fullmatch(r"[A-Za-z0-9-]{3,80}", edit):
            raise ValueError("Invalid provider identity")
        key = kind + ":" + list_id
        if key in seen:
            raise ValueError("Duplicate provider identity")
        seen.add(key)
        name = _text(obj, "FullName", 256) or _text(obj, "Name", 256, True)
        active = _text(obj, "IsActive", 5).lower()
        if active not in ("", "true", "false"):
            raise ValueError("Invalid active status")
        rows.append({"kind": kind, "subtype": subtype, "list_id": list_id,
                     "edit_sequence": edit, "name": name,
                     "active": None if not active else active == "true",
                     "account_type": _text(obj, "AccountType", 80) if kind == "Account" else ""})
        if subtype=="ItemService":
            single=obj.find("SalesOrPurchase")
            both=obj.find("SalesAndPurchase")
            if single is not None and both is None and single.find("PricePercent") is None and single.find("Price") is not None:
                rows[-1]["sales_mode"]="SalesOrPurchase"
    if remaining and not rows:
        raise ValueError("Empty continuation page")
    all_rows = state["rows"] + rows
    if len(canonical_rows(all_rows)) > MAX_BYTES:
        raise ValueError("Snapshot exceeds byte limit")
    state.update(rows=all_rows, seen=sorted(seen), pages=state["pages"]+1,
                 iterator=iterator if remaining else "", remaining=remaining if remaining else None)
    if not remaining:
        state["index"] += 1
        state["done"] = state["index"] == len(state["kinds"])
    return state


def canonical_rows(rows):
    return json.dumps(sorted(rows, key=lambda r: (r["kind"], r["list_id"])),
                      sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def summary(state):
    if not state["done"]:
        raise ValueError("Incomplete snapshot")
    rows = state["rows"]
    counts = Counter(row["kind"] for row in rows)
    return {"counts": {kind: counts[kind] for kind in state["kinds"]},
            "total": len(rows), "pages": state["pages"],
            "digest": hashlib.sha256(canonical_rows(rows)).hexdigest()}


def compare(previous, current):
    """Report additions/edits/missing IDs; never delete anything."""
    a = {(r["kind"], r["list_id"]): r for r in previous}
    b = {(r["kind"], r["list_id"]): r for r in current}
    return {"added": len(b.keys()-a.keys()), "changed": sum(a[k] != b[k] for k in a.keys() & b.keys()),
            "missing": len(a.keys()-b.keys()), "unchanged": sum(a[k] == b[k] for k in a.keys() & b.keys())}


# Report only known static validation reasons, not arbitrary provider text.
_FAILURE_REASONS = frozenset((
    "Provider error", "Snapshot limit reached", "Unexpected response envelope",
    "Unexpected response operation", "Master query did not succeed",
    "Missing or invalid iterator count", "Missing continuation identifier",
    "Unexpected Account iterator", "Iterator identity changed",
    "Iterator made no progress", "Provider exceeded page limit",
    "Snapshot exceeds 2000-record diagnostic limit", "Unsupported returned master type",
    "Invalid master response field", "Invalid provider identity",
    "Duplicate provider identity", "Invalid active status",
    "Empty continuation page", "Snapshot exceeds byte limit",
    "Invalid XML size", "Unsafe XML", "Invalid XML",
))


def failure_detail(state,hresult,response,ref,error):
    from .master_preview import response_detail
    kind=state["kinds"][state["index"]] if not state["done"] else "Unknown"
    reason=str(error)
    if reason not in _FAILURE_REASONS:
        reason="Response validation failed"
    return "Snapshot incomplete; no snapshot saved. ("+response_detail(kind,hresult,response,ref)+"; "+reason+")"

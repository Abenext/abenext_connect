"""Prepare a narrowly scoped master write after correlated read preflight.

Internal only: no network, whitelisted method, credential, queue or dispatch.
The future executor must verify company file identity, roles, entitlement,
freshness, durable operation claim and reconciliation before transmitting.
"""
from xml.etree import ElementTree as ET

from . import qbxml
from .master_changes import MasterChange, prepare_change, require_approval


def _same_identity(row, source):
    return (row.get("list_id") == source.list_id
            and row.get("edit_sequence") == source.edit_sequence)


def prepare_write(change, *, scope, preflight_xml, preflight_ref,
                  write_ref, income_xml=None, income_ref=None):
    if not isinstance(change, MasterChange):
        raise ValueError("Master change required")
    require_approval(change, scope)
    qbxml._validate(change.kind, write_ref)
    if write_ref == preflight_ref:
        raise ValueError("Separate request references required")
    # Revalidate approved data before constructing any QBXML.
    draft = prepare_change(scope, change.kind, change.operation, change.ref,
                           requested_by=change.requested_by, name=change.name,
                           email=change.email, phone=change.phone,
                           account_type=change.account_type,
                           income_account=change.income_account,
                           sales_price=change.sales_price if change.kind == "ItemService" else None,
                           source=change.source)
    if draft.digest != change.digest:
        raise ValueError("Invalid or changed master draft")
    result = qbxml.parse_query(preflight_xml, change.kind, preflight_ref)
    if result["remaining"] or result["skipped_percent"]:
        raise ValueError("Incomplete identity preflight")
    records = result["records"]
    if change.operation == "Add":
        # Require exact no-match code or a successful empty lookup.
        # Transport must prove the original query was the exact proposed name.
        if records or not (result["ok"] or result.get("not_found")):
            raise ValueError("Existing record or unsuccessful lookup; review required")
    else:
        if not result["ok"] or len(records) != 1 or not _same_identity(records[0], change.source):
            raise ValueError("Stale master identity or failed lookup")
        # Never silently rename a child list object into a top-level object.
        if ":" in change.source.name or ":" in records[0]["name"]:
            raise ValueError("Hierarchical master modification requires review")
        if change.kind == "ItemService" and records[0]["sales_mode"] != "SalesOrPurchase":
            raise ValueError("Unsupported service pricing mode")
    if ":" in change.name:
        raise ValueError("Hierarchical master creation requires review")
    if change.kind == "ItemService":
        if not income_ref or income_ref in (preflight_ref, write_ref):
            raise ValueError("Separate income account lookup required")
        account = qbxml.parse_query(income_xml, "Account", income_ref)
        rows = account["records"]
        if (not account["ok"] or account["remaining"] or len(rows) != 1
                or not _same_identity(rows[0], change.income_account)
                or not rows[0]["active"]
                or rows[0]["account_type"] not in ("Income", "OtherIncome")):
            raise ValueError("Income account not verified or changed")
    elif income_xml is not None or income_ref is not None:
        raise ValueError("Unexpected income account lookup")
    root = ET.Element("QBXML")
    block = ET.SubElement(root, "QBXMLMsgsRq", onError="stopOnError")
    operation = change.kind + change.operation
    request = ET.SubElement(block, operation + "Rq", requestID=write_ref)
    obj = ET.SubElement(request, operation)
    if change.operation == "Mod":
        ET.SubElement(obj, "ListID").text = change.source.list_id
        ET.SubElement(obj, "EditSequence").text = change.source.edit_sequence
    ET.SubElement(obj, "Name").text = change.name
    if change.kind == "Account" and change.operation == "Add":
        ET.SubElement(obj, "AccountType").text = change.account_type
    if change.kind in ("Customer", "Vendor"):
        if change.phone:
            ET.SubElement(obj, "Phone").text = change.phone
        if change.email:
            ET.SubElement(obj, "Email").text = change.email
    if change.kind == "ItemService":
        mode = ET.SubElement(obj, "SalesOrPurchaseMod" if change.operation == "Mod" else "SalesOrPurchase")
        ET.SubElement(mode, "Price").text = change.sales_price
        ET.SubElement(ET.SubElement(mode, "AccountRef"), "ListID").text = change.income_account.list_id
    return '<?xml version="1.0"?>\n<?qbxml version="13.0"?>\n' + ET.tostring(root, encoding="unicode")


def acknowledge_write(xml, change, ref):
    result = qbxml.parse_response(xml, change.kind, ref, operation=change.operation)
    if not result["ok"]:
        return None
    row = result["records"][0]
    if change.operation == "Mod" and row["list_id"] != change.source.list_id:
        raise ValueError("Unexpected modified identity; reconcile before retry")
    return row

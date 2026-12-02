"""Bounded read-only preview for isolated Desktop diagnostics."""
import ntpath
from .qbxml import query, parse_query

FIELDS = (("sync_customers", "Customer"), ("sync_vendors", "Vendor"),
          ("sync_accounts", "Account"), ("sync_items", "ItemService"))
PAGE_SIZE = 20


def canonical_file(value):
    if not isinstance(value, str) or not value or len(value) > 512 or any(ord(c) < 32 for c in value):
        raise ValueError("Invalid company file path")
    path = ntpath.normpath(value)
    if not ntpath.isabs(path) or not ntpath.splitdrive(path)[0] or not path.lower().endswith(".qbw"):
        raise ValueError("Enter the full Windows .QBW path")
    return ntpath.normcase(path)


def selected_kinds(doc):
    return [kind for field, kind in FIELDS if doc.get(field)]


def start(kind, ref):
    # Deliberately one page per kind. This is not a complete master import.
    return query(kind, ref, iterator="Start", limit=PAGE_SIZE)


def summarize(xml, kind, ref):
    result = parse_query(xml, kind, ref)
    if not result["ok"] and not result.get("not_found"):
        raise ValueError("Master preview query failed")
    if len(result["records"]) > PAGE_SIZE:
        raise ValueError("Oversized master preview page")
    return {"kind": kind, "count": len(result["records"]),
            "remaining": result["remaining"], "skipped": result["skipped_percent"],
            "names": [row["name"][:140] for row in result["records"]]}

"""Bounded direct-file import selection; never infer removal."""
from pathlib import PurePath
from abenext_connect.intelligence.draft_policy import MAX_FILE,MIME_TYPES


def select(listing,known,limit=3):
    if type(limit) is not int or not 1<=limit<=3:raise ValueError("Invalid batch limit")
    if listing.get("more") is not False:raise ValueError("Complete bounded folder inventory required")
    rows=listing.get("items")
    if not isinstance(rows,list):raise ValueError("Invalid folder inventory")
    return [r["id"] for r in rows if r["id"] not in known and r["type"]=="File"
        and type(r.get("size")) is int and 0<r["size"]<=MAX_FILE
        and PurePath(r["name"]).suffix.lower() in MIME_TYPES][:limit]

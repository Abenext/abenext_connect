"""Requested scheduling is configuration, not commercial activation."""
INTERVALS={"Manual":0,"15 minutes":15,"30 minutes":30,"Hourly":60,"Daily":1440}
DIRECTIONS=("Import only","Export only","Two-way")


def normalize(direction,frequency,requested):
    if direction not in DIRECTIONS or frequency not in INTERVALS or type(requested) is not bool:
        raise ValueError("Choose a valid direction and interval")
    if requested and frequency=="Manual":
        raise ValueError("Select an automatic interval first")
    return {"direction":direction,"frequency":frequency,"interval_minutes":INTERVALS[frequency],
            "requested":requested,"effective_enabled":False}


def due(last_epoch,now_epoch,minutes):
    if type(last_epoch) is not int or type(now_epoch) is not int or type(minutes) is not int:
        return False
    return minutes in (15,30,60,1440) and 0<=last_epoch<=now_epoch and now_epoch-last_epoch>=minutes*60


def preview_candidates(listing, imported_ids, originals, plans, direction):
    """Classify a bounded inventory; no claim of equality from filenames."""
    from pathlib import PurePath
    from abenext_connect.intelligence.draft_policy import MIME_TYPES, MAX_FILE
    if direction not in DIRECTIONS:
        raise ValueError("Choose a valid sync direction")
    remote=listing["items"]
    names={row["name"].casefold() for row in remote}
    known=set(imported_ids)
    by_draft={row["draft"]:row["journal_state"] for row in plans}
    incoming=[]
    outgoing=[]
    if direction!="Export only":
        for row in remote:
            if row["type"]!="File":
                continue
            supported=PurePath(row["name"]).suffix.lower() in MIME_TYPES
            size=row.get("size")
            if row["id"] in known:
                status="Previously imported version"
            elif not supported:
                status="Unsupported document type"
            elif type(size) is not int or not 0<size<=MAX_FILE:
                status="Size unknown or outside import limit"
            else:
                status="Import candidate"
            incoming.append({"id":row["id"],"name":row["name"],"size":size,"status":status,
                             "actionable":status=="Import candidate",
                             "recheck":status=="Previously imported version" and supported and type(size) is int and 0<size<=MAX_FILE})
    if direction!="Import only":
        for row in originals:
            if row["name"] in by_draft:
                status="Existing upload plan: "+str(by_draft[row["name"]])
            elif row["original_name"].casefold() in names:
                status="Remote name conflict; review required"
            elif listing["more"]:
                status="Incomplete remote listing; cannot verify filename"
            else:
                status="Prepare export candidate"
            outgoing.append({"id":row["name"],"name":row["original_name"],"size":row["byte_count"],
                             "status":status,"actionable":status=="Prepare export candidate"})
    return {"incoming":incoming,"outgoing":outgoing,"more":bool(listing["more"])}

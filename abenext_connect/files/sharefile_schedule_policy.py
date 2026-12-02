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

"""Pure UTC scheduling and run fences."""
INTERVALS={"Manual":0,"15 minutes":900,"30 minutes":1800,"Hourly":3600,"Daily":86400}
INTEGRATIONS={"QuickBooks Online":"connect.finance","ShareFile":"connect.files"}
ACTIVE=frozenset(("Queued","Running"))
STALE=1800


def settings(integration,frequency,requested):
    if integration not in INTEGRATIONS or frequency not in INTERVALS or type(requested) is not bool:
        raise ValueError("Invalid schedule")
    if requested and not INTERVALS[frequency]:
        raise ValueError("Choose an automatic frequency")


def next_slot(now,frequency):
    interval=INTERVALS[frequency]
    if type(now) is not int or now<0 or not interval:
        raise ValueError("Invalid automatic interval")
    return (now//interval+1)*interval


def due(requested,frequency,slot,now):
    return bool(requested and INTERVALS.get(frequency) and type(slot) is int and type(now) is int and 0<slot<=now)


def stale(state,started,now):
    return state in ACTIVE and type(started) is int and type(now) is int and now-started>=STALE

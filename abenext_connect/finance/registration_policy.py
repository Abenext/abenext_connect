"""Persistent Desktop registration identity and manual/automatic cadence."""
import math
from uuid import NAMESPACE_URL,uuid5

INTERVALS={"Manual":0,"15 minutes":15,"30 minutes":30,"Hourly":60}


def interval(frequency):
    if frequency not in INTERVALS:
        raise ValueError("Choose Manual, 15 minutes, 30 minutes or Hourly")
    return INTERVALS[frequency]


def due(last_start,frequency,now):
    try:
        last=float(last_start or 0)
        return math.isfinite(last) and 0<=last<=now and now-last>=max(60,interval(frequency)*60)
    except (TypeError,ValueError):
        return False


def ids(site,company):
    owner=uuid5(NAMESPACE_URL,"abenext-connect:desktop-persistent-read-v1")
    return owner,uuid5(owner,site+":"+company)


def permitted(requested,operator_verified,entitled,current):
    return bool(requested and operator_verified is True and entitled is True and current is True)

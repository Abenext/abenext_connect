"""Read-only scheduled integration-test policy. Not a commercial entitlement."""
import math

INTERVALS = {"15 minutes": 15, "30 minutes": 30, "Hourly": 60}
AUTH_SECONDS = 24 * 60 * 60


def interval_for(value):
    if value not in INTERVALS:
        raise ValueError("Select 15 minutes, 30 minutes or Hourly and save first.")
    return INTERVALS[value]


def authorized(enabled, expires, now):
    try:
        end = float(expires)
        return bool(enabled) and math.isfinite(end) and now < end
    except (TypeError, ValueError):
        return False


def due(last_start, minutes, now):
    if minutes not in INTERVALS.values():
        return False
    try:
        last = float(last_start or 0)
        return math.isfinite(last) and 0 <= last <= now and now - last >= minutes * 60
    except (TypeError, ValueError):
        return False

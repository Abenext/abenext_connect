"""Durable operation state machine, independent of provider APIs.

A transactional store must enforce unique operation keys, lease ownership and
compare-and-swap version updates. This policy does not itself persist records.
"""
from dataclasses import dataclass, replace
import re


@dataclass(frozen=True)
class Operation:
    key: str
    state: str = "Pending"
    attempt: int = 0
    version: int = 0
    lease: str = ""

    def __post_init__(self):
        if not isinstance(self.key, str) or not re.fullmatch(r"[a-f0-9]{64}", self.key):
            raise ValueError("Invalid operation key")


def claim(op, lease, expected_version):
    if op.version != expected_version or op.state not in ("Pending", "Confirmed failed"):
        raise ValueError("Operation cannot be claimed")
    if not isinstance(lease, str) or not re.fullmatch(r"[a-f0-9]{32,64}", lease):
        raise ValueError("Invalid lease")
    if op.attempt >= 3:
        raise ValueError("Retry limit reached")
    return replace(op, state="Claimed", lease=lease, attempt=op.attempt + 1, version=op.version + 1)


def transition(op, lease, expected_version, event):
    if op.version != expected_version or not lease or op.lease != lease:
        raise ValueError("Stale operation lease")
    allowed = {
        ("Claimed", "dispatch"): "Dispatched",
        ("Claimed", "cancel"): "Confirmed failed",
        ("Dispatched", "acknowledge"): "Succeeded",
        ("Dispatched", "confirmed_no_effect"): "Confirmed failed",
        ("Dispatched", "timeout"): "Unknown outcome",
        ("Dispatched", "lease_expired"): "Unknown outcome",
        ("Unknown outcome", "verified_applied"): "Succeeded",
        ("Unknown outcome", "verified_not_applied"): "Confirmed failed",
        ("Unknown outcome", "conflict"): "Conflict",
    }
    state = allowed.get((op.state, event))
    if state is None:
        raise ValueError("Invalid state transition")
    return replace(op, state=state, version=op.version + 1,
                   lease=lease if state in ("Claimed", "Dispatched", "Unknown outcome") else "")

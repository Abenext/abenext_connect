"""Pure two-way reconciliation policy shared by finance and files.

The caller must supply authorized, provider-verified snapshots and a durable
last-successful baseline for ONE mapped record. No I/O or automatic execution.
None denotes unknown/absent; it is never authorization to delete.
"""
from dataclasses import dataclass
from enum import Enum
import hashlib
import json
import re


class Direction(str, Enum):
    IMPORT = "Import only"
    EXPORT = "Export only"
    BOTH = "Two-way"


class Action(str, Enum):
    NONE = "No change"
    IMPORT = "Import"
    EXPORT = "Export"
    LINK_REVIEW = "Review identity"
    CONFLICT = "Review conflict"
    MISSING = "Review missing record"
    BLOCKED = "Direction disabled"
    UNKNOWN = "Reconcile unknown outcome"


def _label(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value) > 256:
        raise ValueError("Invalid scoped identity")
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Invalid scoped identity")
    return value


@dataclass(frozen=True)
class Scope:
    business: str
    integration: str
    mapping: str
    kind: str
    logical_id: str

    def __post_init__(self):
        for value in (self.business, self.integration, self.mapping, self.kind, self.logical_id):
            _label(value)
        if self.integration not in ("quickbooks_desktop", "quickbooks_online", "sharefile", "whatsapp_reply"):
            raise ValueError("Unsupported integration")


@dataclass(frozen=True)
class Snapshot:
    record_id: str
    revision: str
    digest: str

    def __post_init__(self):
        _label(self.record_id)
        _label(self.revision)
        if not isinstance(self.digest, str) or not re.fullmatch(r"[0-9a-f]{64}", self.digest):
            raise ValueError("Expected SHA-256 digest")


@dataclass(frozen=True)
class Baseline:
    local: Snapshot
    remote: Snapshot

    def __post_init__(self):
        if not isinstance(self.local, Snapshot) or not isinstance(self.remote, Snapshot):
            raise ValueError("Both acknowledged snapshots required")
        if self.local.digest != self.remote.digest:
            raise ValueError("Baseline must describe equivalent normalized content")


@dataclass(frozen=True)
class Decision:
    action: Action
    reason: str


def plan(local, remote, baseline=None, *, direction=Direction.BOTH,
         outcome_unknown=False):
    """Compare normalized content against a previously acknowledged baseline.

    Callers must resolve IDs and capture version preconditions before executing.
    This function never infers a deletion or links unrelated matching names.
    """
    direction = Direction(direction)
    for snapshot in (local, remote):
        if snapshot is not None and not isinstance(snapshot, Snapshot):
            raise ValueError("Invalid snapshot")
    if baseline is not None and not isinstance(baseline, Baseline):
        raise ValueError("Invalid baseline")
    if outcome_unknown:
        return Decision(Action.UNKNOWN, "Confirm previous operation before retry")
    if baseline is None:
        if local is None and remote is None:
            return Decision(Action.NONE, "No observed records")
        if local is not None and remote is not None:
            return Decision(Action.LINK_REVIEW, "Existing identities require explicit mapping")
        action = Action.IMPORT if local is None else Action.EXPORT
    else:
        if local is None or remote is None:
            return Decision(Action.MISSING, "Mapped record missing; no automatic deletion or recreation")
        if local.record_id != baseline.local.record_id or remote.record_id != baseline.remote.record_id:
            return Decision(Action.LINK_REVIEW, "Mapped record identity changed")
        if local.digest == remote.digest:
            return Decision(Action.NONE, "Equivalent normalized content")
        changed_local = local.digest != baseline.local.digest
        changed_remote = remote.digest != baseline.remote.digest
        if changed_local and changed_remote:
            return Decision(Action.CONFLICT, "Both sides changed since last acknowledgement")
        action = Action.EXPORT if changed_local else Action.IMPORT
    if ((action == Action.IMPORT and direction == Direction.EXPORT)
            or (action == Action.EXPORT and direction == Direction.IMPORT)):
        return Decision(Action.BLOCKED, "Requested direction is disabled")
    return Decision(action, "One-sided content change or new record")


def operation_key(scope, action, local, remote):
    """Deterministic operation fingerprint, NOT a durable uniqueness guarantee.

    The execution layer must claim this key transactionally, enforce version
    preconditions and reconcile uncertain remote results before any retry.
    """
    if not isinstance(scope, Scope):
        raise ValueError("Verified mapping scope required")
    action = Action(action)
    if action not in (Action.IMPORT, Action.EXPORT):
        raise ValueError("Only transfer actions have operation keys")
    for snapshot in (local, remote):
        if snapshot is not None and not isinstance(snapshot, Snapshot):
            raise ValueError("Invalid snapshot")
    if (action == Action.IMPORT and remote is None) or (action == Action.EXPORT and local is None):
        raise ValueError("Transfer source required")
    def parts(snapshot):
        return None if snapshot is None else [snapshot.record_id, snapshot.revision, snapshot.digest]
    payload = [scope.business, scope.integration, scope.mapping, scope.kind,
               scope.logical_id, action.value, parts(local), parts(remote)]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()

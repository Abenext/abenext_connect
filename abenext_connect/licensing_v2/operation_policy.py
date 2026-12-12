"""Local recovery evidence only; central server owns all reservations and counters."""
import hashlib
import re
import json
from pathlib import Path
from .reference import canonical,scope_digest

REGISTRY=json.loads(Path(__file__).with_name("registry.json").read_text(encoding="utf-8"))
FEATURES={name:(frozenset(entry["actions"]),entry["meter"])
          for name,entry in REGISTRY["features"].items()
          if entry["product"]=="abenext_connect" and entry["status"]=="approved"}
GRANT_ACTIONS=frozenset(("receive","send","schedule","ai_draft","call","sync"))


def operation(feature,action,operation_id,company_scope,payload,units=0):
    if action not in GRANT_ACTIONS or feature not in FEATURES or action not in FEATURES[feature][0]:
        raise ValueError("Unknown Connect feature/action")
    if not isinstance(operation_id,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{8,128}",operation_id):
        raise ValueError("Stable operation ID required")
    if not isinstance(company_scope,str) or not re.fullmatch(r"[a-f0-9]{64}",company_scope):
        raise ValueError("Exact local company scope required")
    meter=FEATURES[feature][1]
    if type(units) is not int or not 0<=units<=100000 or (meter is None and units) or (meter is not None and units==0):
        raise ValueError("Invalid requested units")
    if feature=="connect.whatsapp.send" and units!=1:
        raise ValueError("One message per operation")
    if not isinstance(payload,dict):
        raise ValueError("Canonical operation payload required")
    result={"feature":feature,"action":action,"operation_id":operation_id,
        "scope_digest":scope_digest("company",company_scope),
        "payload_digest":hashlib.sha256(canonical(payload)).hexdigest()}
    if meter:result.update(meter=meter,units=units)
    return result


def can_reserve(state):
    # Only a never-started operation can obtain/renew a grant. No reissue
    # from Started, Held, Settled, Released or settlement-pending.
    return state in ("Requested","Reserved")


def outcome_allowed(state,previous,outcome):
    if outcome not in ("used","unused","unknown"):return False
    if state=="Reserved":return outcome=="unused"
    if state=="Started":return not previous
    if state in ("Settlement pending","Held"):
        return previous==outcome or (previous=="unknown" and outcome in ("used","unused"))
    return False

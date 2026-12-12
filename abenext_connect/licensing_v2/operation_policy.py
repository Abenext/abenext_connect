"""Local recovery evidence only; central server owns all reservations and counters."""
import hashlib
import re
from .reference import canonical,scope_digest

FEATURES={
    "connect.finance":({"read","write","sync","schedule"},None),
    "connect.documents":({"read","write","receive"},None),
    "connect.intelligence":({"read","write","schedule"},None),
    "connect.files":({"read","write","sync","schedule"},None),
    "connect.whatsapp":({"read","write","receive"},None),
    "connect.mail":({"read","write","receive","schedule"},None),
    "connect.chat":({"read","write","receive"},None),
    "connect.voice":({"read","write","call"},None),
    "connect.portal":({"read","write","receive"},None),
    "connect.automation":({"read","write","schedule","sync"},None),
    "connect.control_center":({"read","write"},None),
    "connect.whatsapp.send":({"send"},"messages.count"),
    "connect.whatsapp.public_faq_draft":({"ai_draft"},"ai.units"),
}


def operation(feature,action,operation_id,company_scope,payload,units=0):
    if feature not in FEATURES or action not in FEATURES[feature][0]:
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

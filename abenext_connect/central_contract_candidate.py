"""Unapproved Connect grant and AI task validation proposal.

This module deliberately has no transport, signing keys, grant cache, or
entitlement adapter binding. Validation alone does not authorize anything.
"""
import re
from .entitlements import FEATURE_IDS

HEX=r"[a-f0-9]{64}"
ACTIONS=frozenset(("read","write","receive","send","schedule","ai_draft"))
MAX_TTL=120

def _id(value,pattern=HEX):
    if not isinstance(value,str) or not re.fullmatch(pattern,value):raise ValueError("Invalid contract identity")
    return value

def request(site,customer,company,server_customer,feature,action,operation,nonce):
    if feature not in FEATURE_IDS or action not in ACTIONS:raise ValueError("Unknown scoped feature/action")
    return {"contract":"connect-candidate-v1","site":_id(site),"customer":_id(customer),"company_scope":_id(company),
            "server_customer":_id(server_customer,r"[A-Za-z0-9_-]{1,128}"),"feature":feature,
            "action":action,"operation":_id(operation),"nonce":_id(nonce)}

def validate_candidate_grant(expected,grant,now,*,signature_verified=False):
    """Structural binding proposal only, not a usable authorization."""
    if signature_verified is not True:raise ValueError("Cryptographic verification required")
    if not isinstance(grant,dict) or set(grant)!=set(expected)|{"decision","issued_at","expires_at","grant_id","reservation_id","revocation_epoch"}:
        raise ValueError("Unknown grant shape")
    if any(grant[k]!=v for k,v in expected.items()):raise ValueError("Grant does not bind exact request")
    if grant["decision"]!="allow":raise ValueError("Grant denied")
    issued=grant["issued_at"];expires=grant["expires_at"];rev=grant["revocation_epoch"]
    if any(type(v) is not int for v in (issued,expires,rev,now)) or not 0<=rev or not issued<=now<expires or expires-issued>MAX_TTL:
        raise ValueError("Grant timing differs")
    _id(grant["grant_id"]);_id(grant["reservation_id"])
    # Caller must recheck revocation and reserve usage at the Server.
    return {"grant_id":grant["grant_id"],"reservation_id":grant["reservation_id"],"revocation_epoch":rev,"expires_at":expires}

def bot_task(scope,question,faq):
    if scope.get("feature")!="connect.intelligence" or scope.get("action")!="ai_draft":raise ValueError("Exact AI draft scope required")
    from .communications.bot_ai_policy import normalize
    from .communications.bot_policy import text
    entries=normalize(faq)
    # Public FAQ / sanitized question only; no contact, document, credentials,
    # account balance, raw inbox history or arbitrary provider options.
    return {"task":"connect.whatsapp.public_faq_draft.candidate.v1","question":text(question,1000),
            "knowledge":[{"id":i,"question":x["question"],"answer":x["answer"]} for i,x in enumerate(entries)],
            "output_mode":"human_review_only","max_reply_chars":500}

def settlement(reservation,operation,outcome):
    if outcome not in ("confirmed_used","confirmed_unused","unknown"):raise ValueError("Unknown usage outcome")
    return {"reservation_id":_id(reservation),"operation":_id(operation),"outcome":outcome}

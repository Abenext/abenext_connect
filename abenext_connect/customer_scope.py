"""Pure authorization rules for customer/company/document boundaries.

A customer label, company hint or caller-provided user is never authority.
Membership and document grant must both be present, current and enabled.
"""
import hashlib
import json
import re


def key(*parts):
    return hashlib.sha256(json.dumps(parts,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()


def label(value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=140 or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError("Enter a valid name (1–140 characters).")
    return value.strip()


def code(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,39}",value):
        raise ValueError("Customer code must be 2–40 lowercase letters, numbers or hyphens.")
    return value


def mobile_number(value):
    if value in (None,""):
        return ""
    if not isinstance(value,str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}",value):
        raise ValueError("Enter an international mobile number in E.164 format.")
    return value


def allows_document(actor, customer, company, membership, grant, draft, current_revision, user_enabled):
    if not actor or actor in ("Guest","Administrator") or not user_enabled:
        return False
    if not all(x and x.get("enabled") in (1,True) for x in (customer,company,membership,grant)):
        return False
    return (company.get("customer")==customer.get("name")==membership.get("customer")==grant.get("customer")
            and company.get("name")==membership.get("company_scope")==grant.get("company_scope")
            and membership.get("member")==actor and grant.get("membership")==membership.get("name")
            and company.get("configuration")==draft.get("configuration")
            and grant.get("draft")==draft.get("name")
            and grant.get("source_digest")==draft.get("content_digest")
            and grant.get("configuration_revision")==draft.get("configuration_revision")==current_revision
            and draft.get("review_status")=="Approved for review")

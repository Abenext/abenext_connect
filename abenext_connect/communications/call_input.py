"""Pure validation of local Engage handoff input. No dialing authority."""
import re


def validate(phone,purpose,consent_reference,confirmation):
    if confirmation!="CONFIRM_APPROVED_RECIPIENT_CALL_CONSENT":
        raise ValueError("Confirm recipient consent.")
    if not isinstance(phone,str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}",phone):
        raise ValueError("Use E.164 number.")
    for value in (purpose,consent_reference):
        if not isinstance(value,str) or not 3<=len(value.strip())<=240 or any(ord(ch)<32 or ord(ch)==127 for ch in value):
            raise ValueError("Enter bounded purpose and consent reference.")
    return phone,purpose.strip(),consent_reference.strip()

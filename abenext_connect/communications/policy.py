"""Communication configuration and local synthetic inbox policy.

No credentials, webhook authentication, provider reads or message sends.
"""
import re
import unicodedata

SIGNED_PROVIDERS=("Meta WhatsApp","Twilio WhatsApp")
PLANNED_PROVIDERS=("360dialog WhatsApp","Gupshup WhatsApp","Infobip WhatsApp","Vonage WhatsApp","Sinch WhatsApp")
WHATSAPP_PROVIDERS=SIGNED_PROVIDERS+PLANNED_PROVIDERS
PROVIDERS=WHATSAPP_PROVIDERS+("Frappe Email",)


def provider_status(provider):
    if provider in SIGNED_PROVIDERS:return "Signed receive adapter prepared; live verification pending"
    if provider in PLANNED_PROVIDERS:return "Registration and request builder; live adapter pending"
    return "Frappe mailbox mapping; activation gated"


def clean(value,maximum):
    if not isinstance(value,str):
        raise ValueError("Text required")
    value=unicodedata.normalize("NFC",value.strip())
    if not value or len(value)>maximum or any(unicodedata.category(ch).startswith("C") for ch in value):
        raise ValueError("Invalid bounded text")
    return value


def channel(provider,identity,email_account=""):
    if provider not in PROVIDERS:
        raise ValueError("Choose a supported configuration")
    identity=clean(identity,140)
    if provider=="Meta WhatsApp":
        if not re.fullmatch(r"[0-9]{5,32}",identity) or email_account:
            raise ValueError("Use the Meta phone number ID")
    elif provider in ("Twilio WhatsApp",)+PLANNED_PROVIDERS:
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}",identity) or email_account:
            raise ValueError("Use an E.164 WhatsApp number")
    else:
        if not isinstance(email_account,str) or not email_account.strip():
            raise ValueError("Choose an existing Frappe Email Account")
        email_account=clean(email_account,140)
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",identity):
            raise ValueError("Email account must have an email address")
        identity=identity.casefold()
    return {"provider":provider,"identity":identity,"email_account":email_account}


def sample(reference,sender,text):
    reference=clean(reference,64)
    if not re.fullmatch(r"[a-zA-Z0-9_.-]+",reference):
        raise ValueError("Use a synthetic sample reference")
    return {"sample_reference":reference,"sender_label":clean(sender,100),"message_text":clean(text,2000)}

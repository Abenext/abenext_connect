"""Bounded, signed WhatsApp text messages; no attachments or outbound calls."""
import hashlib
import hmac
import json
import re
from urllib.parse import parse_qsl

MAX_BODY=65536
MAX_MESSAGES=20


def secret(value):
    if not isinstance(value,str) or not 16<=len(value)<=256 or not value.isascii() or any(ch.isspace() for ch in value):
        raise ValueError("Enter provider signing secret (16–256 characters)")
    return value


def account(provider,value):
    pattern=r"[0-9]{5,32}" if provider=="Meta WhatsApp" else r"AC[0-9a-fA-F]{32}" if provider=="Twilio WhatsApp" else None
    if not pattern or not isinstance(value,str) or not re.fullmatch(pattern,value):
        raise ValueError("Enter exact provider account ID")
    return value


def verification_digest(token):
    return hashlib.sha256(secret(token).encode()).hexdigest()


def challenge(mode,token,challenge_value,digest):
    if mode!="subscribe" or not isinstance(challenge_value,str) or not re.fullmatch(r"[0-9]{1,64}",challenge_value):
        raise ValueError("Invalid challenge")
    if not hmac.compare_digest(verification_digest(token),digest or ""):
        raise PermissionError("Invalid verification token")
    return challenge_value


def _raw(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_BODY:
        raise ValueError("Invalid webhook size")


def meta_signature(raw,signature,signing_secret):
    _raw(raw)
    if not isinstance(signature,str) or not re.fullmatch(r"sha256=[0-9a-f]{64}",signature):
        raise PermissionError("Invalid signature")
    expected="sha256="+hmac.new(secret(signing_secret).encode(),raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature,expected):raise PermissionError("Invalid signature")


def _unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("Duplicate JSON key")
        result[k]=v
    return result


def message(provider_id,sender,text):
    if not isinstance(provider_id,str) or not re.fullmatch(r"[A-Za-z0-9_.=+-]{1,240}",provider_id):
        raise ValueError("Invalid provider message ID")
    if not isinstance(sender,str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}",sender):
        raise ValueError("Invalid sender")
    if not isinstance(text,str) or not text.strip() or len(text)>4096 or any(ord(c)<32 and c not in "\r\n\t" or ord(c)==127 for c in text):
        raise ValueError("Invalid message text")
    return {"provider_message_id":provider_id,"sender_address":sender,"message_text":text}


def meta(raw,signature,signing_secret,waba,phone_id,include_media=False,include_evidence=False):
    meta_signature(raw,signature,signing_secret)
    payload=json.loads(raw.decode("utf-8"),object_pairs_hook=_unique)
    if not isinstance(payload,dict) or payload.get("object")!="whatsapp_business_account":
        raise ValueError("Unsupported Meta object")
    entries=payload.get("entry")
    if not isinstance(entries,list) or not 1<=len(entries)<=MAX_MESSAGES:raise ValueError("Invalid entries")
    rows=[]
    for entry in entries:
        if not isinstance(entry,dict) or entry.get("id")!=waba:raise PermissionError("Account differs")
        changes=entry.get("changes")
        if not isinstance(changes,list) or not 1<=len(changes)<=MAX_MESSAGES:raise ValueError("Invalid changes")
        for change in changes:
            if not isinstance(change,dict) or change.get("field")!="messages":raise ValueError("Unsupported change")
            value=change.get("value")
            if not isinstance(value,dict) or value.get("messaging_product")!="whatsapp" or not isinstance(value.get("metadata"),dict) or value["metadata"].get("phone_number_id")!=phone_id:
                raise PermissionError("Channel differs")
            if include_evidence:
                statuses=value.get("statuses",[])
                if not isinstance(statuses,list) or len(statuses)>MAX_MESSAGES:raise ValueError("Invalid statuses")
                for st in statuses:
                    if not isinstance(st,dict):raise ValueError("Invalid status")
                    if st.get("status") not in ("sent","delivered","read","failed"):continue
                    ident=st.get("id");recipient=st.get("recipient_id")
                    if not isinstance(ident,str) or not re.fullmatch(r"wamid\.[A-Za-z0-9_.=+-]{1,234}",ident) or not isinstance(recipient,str) or not re.fullmatch(r"[1-9][0-9]{7,14}",recipient):raise ValueError("Invalid status identity")
                    rows.append({"status_event":st["status"],"provider_message_id":ident,"recipient":"+"+recipient})
                    if len(rows)>MAX_MESSAGES:raise ValueError("Too many events")
            messages=value.get("messages",[])
            if not isinstance(messages,list) or len(messages)>MAX_MESSAGES:raise ValueError("Invalid messages")
            for msg in messages:
                if not isinstance(msg,dict):raise ValueError("Invalid message")
                if msg.get("type")!="text":
                    if include_media:
                        from .media_policy import reference
                        receipt=reference(msg)
                        if receipt:
                            rows.append(receipt)
                            if len(rows)>MAX_MESSAGES:raise ValueError("Too many messages")
                    continue
                if not isinstance(msg.get("text"),dict) or not isinstance(msg.get("from"),str):raise ValueError("Invalid text")
                event=message(msg.get("id"),"+"+msg["from"],msg["text"].get("body"))
                if include_evidence:
                    epoch=msg.get("timestamp")
                    if isinstance(epoch,str) and re.fullmatch(r"[0-9]{10}",epoch):event["provider_epoch"]=epoch
                rows.append(event)
                if len(rows)>MAX_MESSAGES:raise ValueError("Too many text messages")
    return rows


def twilio(raw,signature,signing_secret,callback_url,account_sid,recipient,validator_factory=None,include_media=False):
    _raw(raw)
    if not isinstance(signature,str) or len(signature)>128:raise PermissionError("Invalid signature")
    # Official SDK handles signature computation and all form values.
    # Reject repeated field names instead of ambiguously interpreting them.
    pairs=parse_qsl(raw.decode("utf-8"),keep_blank_values=True,strict_parsing=True,max_num_fields=128,encoding="utf-8",errors="strict")
    params=dict(pairs)
    if len(params)!=len(pairs):raise ValueError("Repeated form field")
    if validator_factory is None:
        from twilio.request_validator import RequestValidator
        validator_factory=RequestValidator
    if not validator_factory(secret(signing_secret)).validate(callback_url,params,signature):
        raise PermissionError("Invalid signature")
    if params.get("AccountSid")!=account_sid or params.get("To")!="whatsapp:"+recipient:
        raise PermissionError("Account or channel differs")
    sender=params.get("From","")
    if not sender.startswith("whatsapp:"):raise ValueError("Not WhatsApp")
    if params.get("NumMedia")!="0":
        if not include_media:return []
        from .twilio_transport import references
        return references(params,account_sid,recipient)
    if not re.fullmatch(r"(?:SM|MM)[0-9a-fA-F]{32}",params.get("MessageSid","")):raise ValueError("Invalid message SID")
    return [message(params["MessageSid"],sender[9:],params.get("Body"))]

"""Pure inbound authenticity and normalization policies.
No public route or permissive fallback; provider and ingress must be verified.
"""
import base64
import hashlib
import hmac
import json
import re
from datetime import datetime
from . import provider_connection as config,webhook_policy as web

def _raw(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=65536:raise ValueError("Invalid body")

def _equal(actual,expected):
    if not isinstance(actual,str) or not hmac.compare_digest(actual,expected):raise PermissionError("Authentication failed")

def basic(raw,header,user,secret):
    _raw(raw)
    if not isinstance(user,str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,64}",user):raise ValueError("Invalid callback user")
    if len(config.secret(secret))<32:raise ValueError("Strong callback secret required")
    expected="Basic "+base64.b64encode((user+":"+secret).encode()).decode()
    _equal(header,expected)
    return json.loads(raw,object_pairs_hook=web._unique)

def sinch(raw,headers,secret,now):
    _raw(raw)
    stamp=headers.get("x-sinch-webhook-signature-timestamp","")
    nonce=headers.get("x-sinch-webhook-signature-nonce","")
    if headers.get("x-sinch-webhook-signature-algorithm")!="HmacSHA256" or not re.fullmatch(r"[0-9]{10}",stamp) or abs(now-int(stamp))>300 or not re.fullmatch(r"[A-Za-z0-9_-]{16,128}",nonce):
        raise PermissionError("Invalid signature metadata")
    if len(config.secret(secret))<32:raise ValueError("Strong callback secret required")
    digest=hmac.new(secret.encode(),raw+b"."+nonce.encode()+b"."+stamp.encode(),hashlib.sha256).digest()
    _equal(headers.get("x-sinch-webhook-signature"),base64.b64encode(digest).decode())
    return json.loads(raw,object_pairs_hook=web._unique),nonce

def _epoch(value):
    if not isinstance(value,str) or len(value)>40:raise ValueError("Invalid timestamp")
    when=datetime.fromisoformat(value.replace("Z","+00:00"))
    if when.tzinfo is None:raise ValueError("Missing time zone")
    return str(int(when.timestamp()))

def _phone(value):
    if not isinstance(value,str):raise ValueError("Invalid sender")
    return value if value.startswith("+") else "+"+value

def normalize(provider,payload,sender,settings):
    settings=config.normalize(provider,settings)
    if not isinstance(payload,dict):raise ValueError("Invalid callback")
    if provider=="Vonage WhatsApp":
        if payload.get("channel")!="whatsapp" or payload.get("message_type")!="text" or _phone(payload.get("to"))!=sender:raise ValueError("Channel differs")
        event=web.message(payload.get("message_uuid"),_phone(payload.get("from")),payload.get("text"))
        event["provider_epoch"]=_epoch(payload.get("timestamp"))
        return [event]
    if provider=="Sinch WhatsApp":
        if payload.get("app_id")!=settings["app_id"] or payload.get("project_id")!=settings["project_id"]:raise ValueError("Application scope differs")
        row=payload.get("message",{});identity=row.get("channel_identity",{})
        business=payload.get("channel_metadata",{}).get("whatsapp",{}).get("sender_phone_number")
        if row.get("direction")!="TO_APP" or identity.get("channel")!="WHATSAPP" or _phone(business)!=sender:raise ValueError("Channel differs")
        event=web.message(row.get("id"),_phone(identity.get("identity")),row.get("contact_message",{}).get("text_message",{}).get("text"))
        event["provider_epoch"]=_epoch(row.get("accept_time"))
        return [event]
    if provider=="Gupshup WhatsApp":
        if payload.get("app")!=settings["app_name"] or payload.get("type")!="message" or payload.get("version")!=2:raise ValueError("App differs")
        row=payload.get("payload",{})
        if row.get("type")!="text" or row.get("source")!=row.get("sender",{}).get("phone"):raise ValueError("Unsupported text")
        # No destination number in this schema: verified app-to-sender binding
        # and trusted ingress are mandatory before any public exposure.
        return [web.message(row.get("id"),_phone(row.get("source")),row.get("payload",{}).get("text"))]
    if provider=="Infobip WhatsApp":
        rows=payload.get("results")
        if not isinstance(rows,list) or not 1<=len(rows)<=20:raise ValueError("Invalid batch")
        result=[]
        for row in rows:
            msg=row.get("message",{})
            if _phone(row.get("to"))!=sender or msg.get("type")!="TEXT":raise ValueError("Channel or type differs")
            result.append(web.message(row.get("messageId"),_phone(row.get("from")),msg.get("text")))
        return result
    if provider=="360dialog WhatsApp":
        if payload.get("object")!="whatsapp_business_account":raise ValueError("Invalid object")
        result=[]
        entries=payload.get("entry")
        if not isinstance(entries,list) or not 1<=len(entries)<=20:raise ValueError("Invalid entries")
        for entry in entries:
            changes=entry.get("changes",[])
            if not isinstance(changes,list) or len(changes)>20:raise ValueError("Invalid changes")
            for change in changes:
                v=change.get("value",{});meta=v.get("metadata",{})
                if change.get("field")!="messages" or v.get("messaging_product")!="whatsapp" or meta.get("phone_number_id")!=settings["phone_id"] or _phone(meta.get("display_phone_number"))!=sender:raise ValueError("Channel differs")
                statuses=v.get("statuses",[])
                if not isinstance(statuses,list) or len(statuses)>20:raise ValueError("Invalid status batch")
                for st in statuses:
                    if not isinstance(st,dict):raise ValueError("Invalid status")
                    status=st.get("status")
                    if status not in ("sent","delivered","read","failed"):continue
                    ident=st.get("id");recipient=_phone(st.get("recipient_id"))
                    if not isinstance(ident,str) or not re.fullmatch(r"wamid\.[A-Za-z0-9_.=+-]{1,234}",ident) or not re.fullmatch(r"\+[1-9][0-9]{7,14}",recipient):raise ValueError("Invalid status identity")
                    result.append({"status_event":status,"provider_message_id":ident,"recipient":recipient})
                    if len(result)>20:raise ValueError("Batch exceeds bound")
                for row in v.get("messages",[]):
                    if row.get("type")!="text":continue
                    event=web.message(row.get("id"),_phone(row.get("from")),row.get("text",{}).get("body"))
                    stamp=row.get("timestamp")
                    if isinstance(stamp,str) and re.fullmatch(r"[0-9]{10}",stamp):event["provider_epoch"]=stamp
                    result.append(event)
                    if len(result)>20:raise ValueError("Batch exceeds bound")
        return result
    raise ValueError("Unsupported provider")


def vonage(raw,header,settings,secret,now):
    """Require official HS256 JWT, exact application/account and raw hash."""
    _raw(raw)
    if not isinstance(header,str) or len(header)>4096 or not header.startswith("Bearer "):raise PermissionError("Signed callback required")
    if len(config.secret(secret))<32:raise ValueError("Strong signature secret required")
    import jwt
    try:
        claims=jwt.decode(header[7:],secret,algorithms=["HS256"],issuer="Vonage",
            options={"require":["iat","jti","iss","payload_hash","api_key","application_id"],"verify_aud":False,"verify_iat":False})
    except jwt.PyJWTError:raise PermissionError("Invalid JWT") from None
    settings=config.normalize("Vonage WhatsApp",settings)
    if (claims["api_key"]!=settings["api_key"] or claims["application_id"]!=settings["app_id"]
        or type(claims["iat"]) is not int or abs(now-claims["iat"])>300
        or not isinstance(claims["jti"],str) or not re.fullmatch(config.UUID,claims["jti"])):
        raise PermissionError("Callback identity or freshness differs")
    _equal(claims["payload_hash"],hashlib.sha256(raw).hexdigest())
    return json.loads(raw,object_pairs_hook=web._unique),claims["jti"]

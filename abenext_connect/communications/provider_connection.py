"""Additional WhatsApp provider read-only diagnostics.

A successful GET proves only the documented resource access, not sender
ownership, callback authenticity, permission to send or message delivery.
Never return raw provider responses or credentials.
"""
import json
import re
import time

UUID=r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"
ULID=r"[0-7][0-9A-HJKMNP-TV-Z]{25}"
FIELDS={
    "360dialog WhatsApp":{"phone_id":r"[0-9]{5,32}"},
    "Gupshup WhatsApp":{"app_id":UUID,"app_name":r"[A-Za-z0-9_.-]{1,100}"},
    "Infobip WhatsApp":{"host":r"[a-z0-9]{1,64}\.api(?:-[a-z]{2,8})?\.infobip\.com"},
    "Vonage WhatsApp":{"app_id":UUID,"api_key":r"[A-Za-z0-9_-]{4,64}"},
    "Sinch WhatsApp":{"project_id":UUID,"app_id":ULID,"region":r"(?:eu|us|br)","access_key":r"[A-Za-z0-9_-]{4,128}"},
}
LABELS={"phone_id":"Meta phone number ID","app_id":"Application ID","app_name":"Application name",
        "host":"Infobip API hostname","api_key":"Account API key","project_id":"Project ID",
        "region":"Region (eu/us/br)","access_key":"Access key ID"}

def normalize(provider,values):
    fields=FIELDS.get(provider)
    if not fields or not isinstance(values,dict) or set(values)!=set(fields):
        raise ValueError("Exact provider settings required")
    for key,pattern in fields.items():
        value=values[key]
        if not isinstance(value,str) or not re.fullmatch(pattern,value):
            raise ValueError("Invalid "+LABELS[key])
    return dict(values)

def secret(value):
    if not isinstance(value,str) or not 8<=len(value)<=4096 or any(ord(c)<33 or ord(c)>126 for c in value):
        raise ValueError("Invalid API credential")
    return value

def request(provider,sender,settings,credential):
    from .provider_requests import number
    values=normalize(provider,settings)
    credential=secret(credential)
    phone=number(sender)
    if provider=="360dialog WhatsApp":
        return "https://waba-v2.360dialog.io/health_status",{"D360-API-KEY":credential},None
    if provider=="Gupshup WhatsApp":
        return "https://api.gupshup.io/wa/app/"+values["app_id"]+"/business",{"apikey":credential},None
    if provider=="Infobip WhatsApp":
        return "https://"+values["host"]+"/whatsapp/2/senders/"+phone+"/templates",{"Authorization":"App "+credential},None
    if provider=="Vonage WhatsApp":
        return "https://api.nexmo.com/v2/applications/"+values["app_id"],{},(values["api_key"],credential)
    if provider=="Sinch WhatsApp":
        return "https://"+values["region"]+".conversation.api.sinch.com/v1/projects/"+values["project_id"]+"/apps/"+values["app_id"],{},(values["access_key"],credential)
    raise ValueError("Unknown provider")

def result(provider,settings,payload):
    values=normalize(provider,settings)
    if not isinstance(payload,dict) or payload.get("error"):raise ValueError("Provider did not confirm access")
    if provider=="360dialog WhatsApp":
        health=payload.get("health_status")
        if not isinstance(health,dict):raise ValueError("Missing messaging health")
        entities=health.get("entities")
        if not isinstance(entities,list) or len(entities)>50:raise ValueError("Missing account entities")
        phones=[x for x in entities if isinstance(x,dict) and x.get("entity_type")=="PHONE_NUMBER"]
        if len(phones)!=1 or phones[0].get("id")!=values["phone_id"]:raise ValueError("Phone identity differs")
        status=health.get("can_send_message")
        if status not in ("AVAILABLE","LIMITED","BLOCKED"):raise ValueError("Unknown messaging health")
        return "Phone ID matched; messaging health "+status
    if provider=="Gupshup WhatsApp":
        if not isinstance(payload.get("business"),dict) or not payload["business"]:raise ValueError("No app business details")
        return "App business resource accessible"
    if provider=="Infobip WhatsApp":
        if not isinstance(payload.get("templates"),list):raise ValueError("Missing template inventory")
        return "Sender template resource accessible"
    if provider=="Vonage WhatsApp":
        if payload.get("id")!=values["app_id"] or not isinstance(payload.get("capabilities"),dict) or not isinstance(payload["capabilities"].get("messages"),dict):
            raise ValueError("Messages application differs")
        return "Application ID and Messages capability matched"
    if provider=="Sinch WhatsApp":
        if payload.get("id")!=values["app_id"]:raise ValueError("Application ID differs")
        channels=payload.get("channel_credentials")
        if not isinstance(channels,list) or not any(isinstance(x,dict) and x.get("channel")=="WHATSAPP" for x in channels):raise ValueError("WhatsApp channel not found")
        return "Application ID and WhatsApp channel matched"
    raise ValueError("Unknown provider")

def _get(url,headers,auth):
    import requests
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.get(url,headers={**headers,"Accept":"application/json","Accept-Encoding":"identity"},
                    auth=auth,timeout=(4,6),allow_redirects=False,stream=True) as response:
                if response.status_code!=200 or response.headers.get("Content-Encoding","identity").lower()!="identity":
                    raise ValueError("Provider access not confirmed")
                chunks=[];size=0;deadline=time.monotonic()+10
                for chunk in response.iter_content(16384):
                    size+=len(chunk)
                    if size>262144 or time.monotonic()>deadline:raise ValueError("Response exceeded bounds")
                    chunks.append(chunk)
                return json.loads(b"".join(chunks))
    except (ValueError,requests.RequestException,OSError):raise ValueError("Provider check failed") from None

def check(provider,sender,settings,credential,getter=None):
    url,headers,auth=request(provider,sender,settings,credential)
    data=(getter or _get)(url,headers,auth)
    return result(provider,settings,data)

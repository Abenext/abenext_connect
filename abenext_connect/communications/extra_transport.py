"""Internal additional-provider HTTP transport. No public send route.

The caller must supply independently authorized, current recipient and
provider service-window evidence. An accepted API response is not delivery.
"""
import json
import re
import time
from . import provider_requests as requests_policy,provider_connection as config

def request(provider,sender,recipient,body,settings,credential):
    settings=config.normalize(provider,settings)
    credential=config.secret(credential)
    spec=requests_policy.build(provider,sender,recipient,body,settings)
    headers={"Accept":"application/json","Accept-Encoding":"identity"}
    auth=None
    if provider=="360dialog WhatsApp":headers["D360-API-KEY"]=credential
    elif provider=="Gupshup WhatsApp":headers["apikey"]=credential
    elif provider=="Infobip WhatsApp":headers["Authorization"]="App "+credential
    elif provider=="Vonage WhatsApp":
        # Account-level Basic authentication; application JWT is separate.
        auth=(settings["api_key"],credential)
    elif provider=="Sinch WhatsApp":auth=(settings["access_key"],credential)
    else:raise ValueError("Unsupported provider")
    return spec,headers,auth

def accepted(provider,payload,recipient):
    if not isinstance(payload,dict) or payload.get("error"):raise ValueError("Unconfirmed provider outcome")
    if provider=="360dialog WhatsApp":
        rows=payload.get("messages",[]);contacts=payload.get("contacts",[])
        if len(rows)!=1 or len(contacts)!=1 or contacts[0].get("wa_id")!=requests_policy.number(recipient):
            raise ValueError("Recipient not confirmed")
        identity=rows[0].get("id")
    elif provider=="Gupshup WhatsApp":
        if payload.get("status")!="submitted":raise ValueError("Not submitted")
        identity=payload.get("messageId")
    elif provider=="Infobip WhatsApp":
        if payload.get("to")!=requests_policy.number(recipient) or payload.get("status",{}).get("groupName") not in ("PENDING","DELIVERED"):raise ValueError("Not accepted")
        identity=payload.get("messageId")
    elif provider=="Vonage WhatsApp":identity=payload.get("message_uuid")
    elif provider=="Sinch WhatsApp":identity=payload.get("message_id")
    else:raise ValueError("Unknown provider")
    if not isinstance(identity,str) or not re.fullmatch(r"[A-Za-z0-9_.=+-]{1,240}",identity):raise ValueError("No confirmed message identifier")
    return {"id":identity,"accepted":True,"delivered":False}

def _post(spec,headers,auth):
    import requests
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.post(spec["url"],headers=headers,auth=auth,json=spec.get("json"),data=spec.get("form"),
                              timeout=(4,6),allow_redirects=False,stream=True) as response:
                if response.status_code not in (200,201,202) or response.headers.get("Content-Encoding","identity").lower()!="identity":raise ValueError("Unconfirmed outcome")
                chunks=[];size=0;deadline=time.monotonic()+10
                for chunk in response.iter_content(16384):
                    size+=len(chunk)
                    if size>65536 or time.monotonic()>deadline:raise ValueError("Bound exceeded")
                    chunks.append(chunk)
                return json.loads(b"".join(chunks))
    except (ValueError,requests.RequestException,OSError):raise ValueError("Unknown provider outcome; never retry automatically") from None

def send(provider,sender,recipient,body,settings,credential,requester=None):
    spec,headers,auth=request(provider,sender,recipient,body,settings,credential)
    return accepted(provider,(requester or _post)(spec,headers,auth),recipient)

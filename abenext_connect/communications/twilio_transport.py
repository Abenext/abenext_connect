"""Internal fixed-host Twilio messaging/media transport.

No redirect, external URL, retry, or public attachment serving. Sending
requires an independently authorized caller; no automatic bot binding.
"""
import base64
import json
import re
import time
from email.utils import parsedate_to_datetime
from . import media_policy as media,reply_policy

def sid(value,prefix):
    if not isinstance(value,str) or not re.fullmatch(r"(?:"+prefix+r")[0-9a-fA-F]{32}",value):
        raise ValueError("Invalid Twilio identity")
    return value

def address(value):
    if not isinstance(value,str) or not re.fullmatch(r"\+[1-9][0-9]{7,14}",value):
        raise ValueError("Invalid WhatsApp address")
    return "whatsapp:"+value

def message_path(account,message):
    return "https://api.twilio.com/2010-04-01/Accounts/"+sid(account,"AC")+"/Messages/"+sid(message,"SM|MM")

def references(params,account,recipient):
    count=params.get("NumMedia","")
    if not isinstance(count,str) or not re.fullmatch(r"(?:[0-9]|10)",count):raise ValueError("Invalid media count")
    result=[]
    message=sid(params.get("MessageSid"),"SM|MM")
    sender=params.get("From","")
    if not sender.startswith("whatsapp:") or address(sender[9:])!=sender or params.get("To")!=address(recipient):
        raise ValueError("Invalid sender or recipient")
    prefix=message_path(account,message)+"/Media/"
    for index in range(int(count)):
        mime=params.get("MediaContentType"+str(index))
        url=params.get("MediaUrl"+str(index))
        if not isinstance(url,str) or not url.startswith(prefix):raise ValueError("Media path differs")
        identity=sid(url[len(prefix):],"ME")
        if mime not in media.TYPES:continue
        result.append({"provider_message_id":message,"sender_address":sender[9:],"media_id":identity,
            "media_type":mime,"content_digest":"not-provided","filename":"whatsapp-"+identity+media.TYPES[mime]})
    return result

def _request(method,url,key,secret,limit,data=None):
    import requests
    sid(key,"SK")
    if not isinstance(secret,str) or not 16<=len(secret)<=256 or any(ord(c)<33 or ord(c)>126 for c in secret):
        raise ValueError("Invalid Twilio API key secret")
    if not url.startswith("https://api.twilio.com/2010-04-01/Accounts/"):
        raise ValueError("Invalid Twilio URL")
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.request(method,url,auth=(key,secret),data=data,headers={"Accept-Encoding":"identity"},
                timeout=(4,6),allow_redirects=False,stream=True) as response:
                if response.status_code!=(201 if method=="POST" else 200) or response.headers.get("Content-Encoding","identity").lower()!="identity":
                    raise ValueError("Twilio outcome not confirmed")
                body=[];size=0;deadline=time.monotonic()+12
                for chunk in response.iter_content(16384):
                    size+=len(chunk)
                    if size>limit or time.monotonic()>deadline:raise ValueError("Twilio response exceeded bound")
                    body.append(chunk)
                return b"".join(body),response.headers.get("Content-Type","").split(";")[0].lower()
    except (ValueError,requests.RequestException,OSError):
        raise ValueError("Twilio operation not confirmed") from None

def _json(url,key,secret,requester=None):
    raw,_=(requester or _request)("GET",url,key,secret,65536)
    obj=json.loads(raw)
    if not isinstance(obj,dict):raise ValueError("Invalid response")
    return obj

def original(account,recipient,sender,message,key,secret,requester=None):
    row=_json(message_path(account,message)+".json",key,secret,requester)
    if (row.get("account_sid")!=account or row.get("sid")!=message or row.get("direction")!="inbound"
        or row.get("from")!=address(sender) or row.get("to")!=address(recipient)):
        raise ValueError("Original message scope differs")
    return row

def download(receipt,account,recipient,key,secret,requester=None):
    original(account,recipient,receipt["sender_address"],receipt["provider_message_id"],key,secret,requester)
    url=message_path(account,receipt["provider_message_id"])+"/Media/"+sid(receipt["media_id"],"ME")
    row=_json(url+".json",key,secret,requester)
    if (row.get("account_sid")!=account or row.get("parent_sid")!=receipt["provider_message_id"]
        or row.get("sid")!=receipt["media_id"] or row.get("content_type")!=receipt["media_type"]):
        raise ValueError("Media metadata differs")
    raw,mime=(requester or _request)("GET",url,key,secret,media.MAX_FILE)
    if mime!=receipt["media_type"]:raise ValueError("Media type differs")
    return media.validate_original(receipt["filename"],base64.b64encode(raw).decode("ascii"))

def reply_preflight(account,recipient,sender,message,body,key,secret,now,requester=None):
    row=original(account,recipient,sender,message,key,secret,requester)
    # Use actual provider timestamp, never local arrival timestamp.
    when=parsedate_to_datetime(row.get("date_sent") or row.get("date_created") or "")
    if when.tzinfo is None or not reply_policy.service_window(int(when.timestamp()),now):
        raise ValueError("Verified 24-hour service window unavailable")
    return {"From":address(recipient),"To":address(sender),"Body":body}

def send(account,fields,key,secret,requester=None):
    if set(fields)!={"From","To","Body"}:raise ValueError("Unsupported send fields")
    for k in ("From","To"):
        if not fields[k].startswith("whatsapp:") or address(fields[k][9:])!=fields[k]:raise ValueError("Invalid address")
    if not isinstance(fields["Body"],str) or not fields["Body"].strip() or len(fields["Body"])>1600:raise ValueError("Invalid body")
    url="https://api.twilio.com/2010-04-01/Accounts/"+sid(account,"AC")+"/Messages.json"
    raw,_=(requester or _request)("POST",url,key,secret,65536,fields)
    row=json.loads(raw)
    return sid(row.get("sid"),"SM|MM")

def delivery_status(account,identity,fields,key,secret,requester=None):
    row=_json(message_path(account,identity)+".json",key,secret,requester)
    if (row.get("account_sid")!=account or row.get("sid")!=identity or row.get("direction")!="outbound-api"
        or row.get("from")!=fields["From"] or row.get("to")!=fields["To"] or row.get("body")!=fields["Body"]
        or row.get("status") not in ("accepted","queued","sending","sent","delivered","read","failed","undelivered","canceled")):
        raise ValueError("Outbound provider record not verified")
    return {"id":identity,"status":row["status"],"accepted":row["status"] not in ("failed","undelivered","canceled"),"delivered":row["status"] in ("delivered","read")}

def verify_send(account,identity,fields,key,secret,requester=None):
    proof=delivery_status(account,identity,fields,key,secret,requester)
    if not proof["accepted"]:raise ValueError("Outbound provider record not verified")
    return proof


def next_delivery_status(current, observed):
    """Monotonic readback; a delayed response cannot undo a delivered message."""
    rank={"accepted":0,"queued":1,"sending":2,"sent":3,"delivered":4,"read":5}
    failures=("failed","undelivered","canceled")
    if current not in rank and current not in failures:raise ValueError("Unknown current delivery state")
    if observed not in rank and observed not in failures:raise ValueError("Unknown observed delivery state")
    if current in failures:return current
    if observed in failures:return observed if rank[current]<4 else current
    return observed if rank[observed]>=rank[current] else current

"""Internal Meta Cloud API send, only authenticated acceptance, not delivery."""
import json
import re
import time
from . import provider_requests as requests_policy

def send(phone_id,version,recipient,body,token,requester=None):
    request=requests_policy.build("Meta WhatsApp",phone_id,recipient,body,{"graph_version":version})
    if requester is None:requester=_post
    response=requester(request,token)
    if not isinstance(response,dict) or response.get("error"):raise ValueError("Unknown outcome")
    rows=response.get("messages");contacts=response.get("contacts")
    if not isinstance(rows,list) or len(rows)!=1 or not isinstance(contacts,list) or len(contacts)!=1:
        raise ValueError("Unknown acceptance")
    if contacts[0].get("wa_id")!=requests_policy.number(recipient):raise ValueError("Recipient differs")
    identity=rows[0].get("id")
    if not isinstance(identity,str) or not re.fullmatch(r"wamid\.[A-Za-z0-9_.=+-]{1,234}",identity):raise ValueError("Invalid message ID")
    return identity

def _post(request,token):
    import requests
    if not isinstance(token,str) or not 16<=len(token)<=4096 or any(ord(c)<33 or ord(c)>126 for c in token):raise ValueError("Invalid token")
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.post(request["url"],json=request["json"],headers={"Authorization":"Bearer "+token,"Accept-Encoding":"identity"},
                              timeout=(4,6),allow_redirects=False,stream=True) as response:
                if response.status_code!=200 or response.headers.get("Content-Encoding","identity").lower()!="identity":raise ValueError("Unknown outcome")
                chunks=[];size=0;deadline=time.monotonic()+10
                for chunk in response.iter_content(16384):
                    size+=len(chunk)
                    if size>65536 or time.monotonic()>deadline:raise ValueError("Response exceeds bound")
                    chunks.append(chunk)
                return json.loads(b"".join(chunks))
    except (ValueError,requests.RequestException,OSError):raise ValueError("Meta outcome unknown") from None

"""Bounded WhatsApp reply buttons and provider-approved utility template preview."""
import re
import json
from urllib.parse import urlencode
from . import provider_requests as requests,bot_policy as bot,media_policy as media

def buttons(recipient,body,options):
    if not isinstance(options,list) or not 1<=len(options)<=3:raise ValueError("One to three reply buttons required")
    rows=[];seen=set();titles=set()
    for option in options:
        if not isinstance(option,dict) or set(option)!={"id","title"}:raise ValueError("Invalid button")
        identity=option["id"];title=bot.text(option["title"],20)
        if not isinstance(identity,str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",identity) or identity in seen or title.casefold() in titles:raise ValueError("Duplicate or invalid button")
        seen.add(identity);titles.add(title.casefold())
        rows.append({"type":"reply","reply":{"id":identity,"title":title}})
    return {"messaging_product":"whatsapp","recipient_type":"individual","to":requests.number(recipient),
            "type":"interactive","interactive":{"type":"button","body":{"text":bot.text(body,1024)},"action":{"buttons":rows}}}

def template_key(name,language):
    if not isinstance(name,str) or not re.fullmatch(r"[a-z0-9_]{1,128}",name) or not isinstance(language,str) or not re.fullmatch(r"[a-z]{2,3}(?:_[A-Z]{2})?",language):raise ValueError("Exact template and language required")
    return name,language

def approved(payload,name,language):
    name,language=template_key(name,language)
    if not isinstance(payload,dict) or not isinstance(payload.get("data"),list) or payload.get("paging",{}).get("next"):raise ValueError("Complete provider template lookup required")
    rows=[r for r in payload["data"] if isinstance(r,dict) and r.get("name")==name and r.get("language")==language]
    if len(rows)!=1:raise ValueError("Unique provider template required")
    row=rows[0]
    if row.get("status")!="APPROVED" or row.get("category")!="UTILITY":raise ValueError("Approved utility template required")
    identity=media.identifier(row.get("id"))
    components=row.get("components")
    # Only static BODY templates; no marketing, auth, variables, media or links.
    if not isinstance(components,list) or len(components)!=1 or components[0].get("type")!="BODY":raise ValueError("Only static text templates supported")
    body=bot.text(components[0].get("text"),1024)
    if "{{" in body or "}}" in body:raise ValueError("Template parameters not supported")
    return {"id":identity,"name":name,"language":language,"body":body,"status":"APPROVED","category":"UTILITY"}

def lookup(account,version,name,language,token,getter=None):
    name,language=template_key(name,language)
    url="https://graph.facebook.com/"+media.version(version)+"/"+media.identifier(account)+"/message_templates?"+urlencode({"name":name,"fields":"id,name,language,status,category,components","limit":50})
    raw,_=(getter or media._get)(url,token,262144)
    return approved(json.loads(raw),name,language)

def template(recipient,proof):
    if not isinstance(proof,dict) or proof.get("status")!="APPROVED" or proof.get("category")!="UTILITY":raise ValueError("Provider approval evidence required")
    name,language=template_key(proof.get("name"),proof.get("language"))
    return {"messaging_product":"whatsapp","recipient_type":"individual","to":requests.number(recipient),
            "type":"template","template":{"name":name,"language":{"code":language}}}

"""Pure provider request builders, not permission to send.

Phone-number WhatsApp session text only; no template, arbitrary URL or
network execution. Caller must verify consent and provider service window.
"""
import json
import re
from . import media_policy as media,twilio_transport as twilio

def _match(value,pattern):
    if not isinstance(value,str) or not re.fullmatch(pattern,value):raise ValueError("Invalid provider configuration")
    return value

def number(value):
    return _match(value,r"\+[1-9][0-9]{7,14}")[1:]

def text(value):
    if not isinstance(value,str) or not value.strip() or len(value)>1600 or any(ord(c)<32 and c not in "\r\n\t" or ord(c)==127 for c in value):raise ValueError("Invalid text")
    return value

def cloud(recipient,body):
    return {"messaging_product":"whatsapp","recipient_type":"individual","to":number(recipient),
            "type":"text","text":{"body":text(body),"preview_url":False}}

def build(provider,sender,recipient,body,settings):
    body=text(body);to=number(recipient)
    if provider=="Meta WhatsApp":
        return {"url":"https://graph.facebook.com/"+media.version(settings["graph_version"])+"/"+media.identifier(sender)+"/messages",
                "auth":"Bearer","json":cloud(recipient,body)}
    if provider=="Twilio WhatsApp":
        return {"url":"https://api.twilio.com/2010-04-01/Accounts/"+twilio.sid(settings["account_sid"],"AC")+"/Messages.json",
                "auth":"Basic API key","form":{"From":twilio.address(sender),"To":twilio.address(recipient),"Body":body}}
    source=number(sender)
    if provider=="360dialog WhatsApp":
        return {"url":"https://waba-v2.360dialog.io/messages","auth":"D360-API-KEY","json":cloud(recipient,body)}
    if provider=="Gupshup WhatsApp":
        return {"url":"https://api.gupshup.io/wa/api/v1/msg","auth":"apikey","form":{
            "channel":"whatsapp","source":source,"destination":to,"src.name":_match(settings["app_name"],r"[A-Za-z0-9_.-]{1,100}"),
            "message":json.dumps({"type":"text","text":body},ensure_ascii=False)}}
    if provider=="Infobip WhatsApp":
        host=_match(settings["host"],r"[a-z0-9]{1,64}\.api(?:-[a-z]{2,8})?\.infobip\.com")
        return {"url":"https://"+host+"/whatsapp/1/message/text","auth":"App","json":{"from":source,"to":to,"content":{"text":body}}}
    if provider=="Vonage WhatsApp":
        region=settings.get("region","api")
        if region not in ("api","api-eu","api-us","api-ap"):raise ValueError("Unsupported region")
        return {"url":"https://"+region+".nexmo.com/v1/messages","auth":"Bearer JWT","json":{
            "channel":"whatsapp","message_type":"text","from":source,"to":to,"text":body}}
    if provider=="Sinch WhatsApp":
        region=settings["region"]
        if region not in ("eu","us","br"):raise ValueError("Unsupported region")
        project=_match(settings["project_id"],r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}")
        app=_match(settings["app_id"],r"[0-9A-Z]{26}")
        return {"url":"https://"+region+".conversation.api.sinch.com/v1/projects/"+project+"/messages:send","auth":"Bearer","json":{
            "app_id":app,"recipient":{"identified_by":{"channel_identities":[{"channel":"WHATSAPP","identity":recipient}]}},
            "message":{"text_message":{"text":body}}}}
    raise ValueError("Unsupported provider")

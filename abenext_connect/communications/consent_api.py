"""Durable channel/recipient consent, explicit revocation, signed STOP intake."""
import time
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.finance import desktop_probe as probe
from . import api,webhook_api as web,provider_requests as requests,bot_policy

DOCTYPE="Abenext Connect Recipient Consent"

def name(channel,recipient):
    requests.number(recipient)
    return c.rules.key("whatsapp-consent",channel,recipient)

def current(ch,recipient):
    key=name(ch.name,recipient)
    return frappe.get_doc(DOCTYPE,key) if frappe.db.exists(DOCTYPE,key) else None

def _save(ch,owner,company,cfg,recipient,state,evidence,actor):
    row=current(ch,recipient)
    values={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
        "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
        "recipient":recipient,"consent_state":state,"evidence":evidence,
        "expires_epoch":str(int(time.time())+86400) if state=="Granted" else "0",
        "changed_by":actor,"changed_at":now_datetime(),"generation":int(row.generation)+1 if row else 1}
    if row:
        if row.customer!=owner.name or row.company_scope!=company.name or row.channel!=ch.name or row.recipient!=recipient:
            raise ValueError("Consent ownership differs")
        frappe.db.set_value(DOCTYPE,row.name,values)
    else:c._insert(DOCTYPE,name(ch.name,recipient),values)

@frappe.whitelist(methods=["POST"])
def update(company_scope,channel,recipient,granted,evidence,confirmation):
    probe._admin()
    if type(granted) is not bool or confirmation!="CONFIRM_DOCUMENTED_RECIPIENT_CONSENT_STATE":raise ValueError("Confirm documented consent state")
    if not isinstance(evidence,str) or not 3<=len(evidence.strip())<=240 or any(ord(x)<32 or ord(x)==127 for x in evidence):raise ValueError("Evidence reference required")
    with probe._lock():
        ch=c._get(api.CHANNEL,channel)
        owner,company,cfg=api._bound(ch,company_scope)
        from .policy import WHATSAPP_PROVIDERS
        if ch.provider not in WHATSAPP_PROVIDERS:raise ValueError("WhatsApp channel required")
        _save(ch,owner,company,cfg,recipient,"Granted" if granted else "Revoked",evidence.strip(),frappe.session.user)
        frappe.db.commit()
        return {"state":"Granted" if granted else "Revoked","expires_in":86400 if granted else 0}

def stop(event,ch,owner,company,cfg):
    key=" ".join(event["message_text"].casefold().split())
    if key in bot_policy.STOP:
        _save(ch,owner,company,cfg,event["sender_address"],"Revoked","Signed incoming opt-out", "Guest")

def require(ch,company,recipient,evidence):
    row=current(ch,recipient)
    if not row:raise ValueError("No durable consent")
    api._bound(row,company.name)
    if (row.channel!=ch.name or int(row.channel_revision)!=int(ch.revision) or row.recipient!=recipient
        or row.consent_state!="Granted" or int(row.expires_epoch or 0)<=int(time.time()) or row.evidence!=evidence):
        raise ValueError("Current documented consent required")
    return int(row.generation)

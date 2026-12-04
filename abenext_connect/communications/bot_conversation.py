"""Persistent per-recipient bot state; explicit review, no automatic sending."""
import json
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import approval_policy as rules
from . import api,bot_api,bot_policy as bot,bot_ai_policy as ai,webhook_api as web,consent_api

CONVERSATION="Abenext Connect Bot Conversation"
TURN="Abenext Connect Bot Turn"

def _view(row):
    return {"name":row.name,"inbound":row.inbound,"action":row.action,"reply":row.draft_reply or "","state":row.state,
            "dispatch_enabled":False,"requires_human_review":True}

@frappe.whitelist(methods=["POST"])
def prepare(company_scope,inbound,confirmation):
    probe._admin()
    if confirmation!="PREPARE_LOCAL_BOT_TURN_ONLY":raise ValueError("Confirm local review only")
    with probe._lock():
        source=c._get(web.MESSAGE,inbound)
        owner,company,cfg=api._bound(source,company_scope)
        ch,_,_,_,_,settings=bot_api._context(company_scope,source.channel)
        if not settings or source.provider!=ch.provider or int(source.channel_revision)!=int(ch.revision):raise ValueError("Current bot and inbound required")
        original={k:source.get(k) for k in ("provider_message_id","sender_address","message_text")}
        if source.get("provider_epoch"):original["provider_epoch"]=source.provider_epoch
        if rules.fingerprint(original)!=source.digest:raise ValueError("Inbound evidence differs")
        identity=c.rules.key("bot-turn",source.name)
        if frappe.db.exists(TURN,identity):
            old=c._get(TURN,identity);api._bound(old,company_scope)
            if old.source_digest!=source.digest:raise ValueError("Prior turn evidence differs")
            return _view(old)
        name=c.rules.key("bot-conversation",ch.name,source.sender_address)
        row=c._get(CONVERSATION,name) if frappe.db.exists(CONVERSATION,name) else None
        if row:
            api._bound(row,company_scope)
            if row.channel!=ch.name or row.recipient!=source.sender_address or int(row.channel_revision)!=int(ch.revision):raise ValueError("Conversation scope changed")
        state=row.state if row else "Open"
        consent=consent_api.current(ch,source.sender_address)
        if consent and consent.consent_state=="Revoked":state="Opted out"
        # Never reopen a suppressed conversation through a message or replay.
        result=ai.preview(bot_api._view(settings)["settings"],json.loads(settings.knowledge_json or "[]"),source.message_text,
            opted_out=state=="Opted out",handed_over=state=="Handed over")
        if result.get("opted_out"):state="Opted out"
        elif state!="Opted out" and (result.get("handed_over") or result["action"]=="Central AI handoff required"):state="Handed over"
        common={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision)}
        if row:
            frappe.db.set_value(CONVERSATION,row.name,{"state":state,"revision":int(row.revision)+1,"updated_at":now_datetime()})
        else:
            if frappe.db.count(CONVERSATION,{"customer":owner.name})>=1000:raise ValueError("Conversation limit reached")
            c._insert(CONVERSATION,name,{**common,"recipient":source.sender_address,"state":state,"revision":1,"updated_at":now_datetime()})
        turn=c._insert(TURN,identity,{**common,"conversation":name,"inbound":source.name,"source_digest":source.digest,
            "bot_revision":int(settings.revision),"action":result["action"],"draft_reply":result["reply"],"state":state,"created_at":now_datetime()})
        frappe.db.commit()
        return _view(turn)

@frappe.whitelist(methods=["GET"])
def history(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    rows=frappe.get_all(TURN,filters={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
        "configuration_revision":str(cfg.modified)},fields=["name"],order_by="creation desc",limit_page_length=100)
    return [_view(c._get(TURN,r.name)) for r in rows]


@frappe.whitelist(methods=["POST"])
def approve_reply(company_scope,turn,consent_note,confirmation):
    """Convert a reviewed live bot draft into the ordinary consented outbox."""
    probe._admin()
    if confirmation!="APPROVE_LIVE_BOT_REPLY":raise ValueError("Explicit draft review required")
    from . import reply_api
    with probe._lock():
        row=c._get(TURN,turn)
        owner,company,cfg=api._bound(row,company_scope)
        source=c._get(web.MESSAGE,row.inbound)
        api._bound(source,company_scope)
        ch,_,_,_,_,settings=bot_api._context(company_scope,row.channel)
        conversation=c._get(CONVERSATION,row.conversation)
        api._bound(conversation,company_scope)
        if (not settings or int(settings.revision)!=int(row.bot_revision)
            or source.digest!=row.source_digest or source.channel!=ch.name
            or conversation.channel!=ch.name or conversation.recipient!=source.sender_address
            or int(row.channel_revision)!=int(ch.revision)
            or int(conversation.channel_revision)!=int(ch.revision)
            or conversation.state!="Open" or row.state!="Open"
            or row.action not in ("Menu","Reply","Portal guidance","FAQ draft")
            or not row.draft_reply):
            raise ValueError("Current unsuppressed bot reply required")
        consent_api.require(ch,company,source.sender_address,consent_note.strip())
        inbound=source.name;body=row.draft_reply
    # The existing prepare API acquires its own site lock and verifies scope,
    # immutable inbound and one-operation uniqueness. Dispatch rechecks consent.
    return reply_api.prepare(company_scope,inbound,body,consent_note,True)

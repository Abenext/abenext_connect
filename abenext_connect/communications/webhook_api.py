"""Scoped signed receive endpoint. Disabled until real grants and verification."""
import hashlib
import frappe
from frappe.utils import now_datetime
from werkzeug.wrappers import Response
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from . import licensing
from abenext_connect.finance import desktop_probe as probe, desktop_probe_protocol as protocol
from abenext_connect.intelligence import draft_api as drafts, approval_policy as rules
from . import api, webhook_policy as policy

SETTING="Abenext Connect Webhook Setting"
MESSAGE="Abenext Connect Inbound Message"
PATH="/api/method/abenext_connect.communications.webhook_api.receive"


def _name(channel):
    return c.rules.key("connect-webhook",channel)


def _url(channel):
    return protocol.site_origin(frappe.conf.get("host_name"),frappe.local.site)+PATH+"?channel="+channel


def _context(company_scope,channel):
    ch=c._get(api.CHANNEL,channel)
    owner,company,cfg=api._bound(ch,company_scope)
    if ch.provider not in ("Meta WhatsApp","Twilio WhatsApp"):raise ValueError("Choose a WhatsApp channel")
    return ch,owner,company,cfg


def _setting(ch):
    name=_name(ch.name)
    return frappe.get_doc(SETTING,name) if frappe.db.exists(SETTING,name) else None


def _current(row,ch,owner,company,cfg):
    return bool(row and row.channel==ch.name and row.customer==owner.name and row.company_scope==company.name
        and row.configuration==cfg.name and row.configuration_revision==str(cfg.modified)
        and int(row.channel_revision)==int(ch.revision))


def _licensed(owner,company):
    return all(guard.scoped_available(feature,owner.name,company.name)
        for feature in ("connect.whatsapp","connect.chat"))


def _effective(row,ch,owner,company,cfg):
    return bool(_current(row,ch,owner,company,cfg) and row.requested
        and frappe.conf.get("abenext_connect_whatsapp_receive_verified") is True
        and _licensed(owner,company))


def _view(row,ch,owner,company,cfg):
    return {"callback_url":_url(ch.name),"configured":_current(row,ch,owner,company,cfg),
        "provider_account":row.provider_account if _current(row,ch,owner,company,cfg) else "",
        "requested":bool(row and row.requested),"receive_enabled":_effective(row,ch,owner,company,cfg),
        "provider_verified":False,"outbound_enabled":False}


@frappe.whitelist(methods=["GET"])
def status(company_scope,channel):
    probe._admin()
    ch,owner,company,cfg=drafts._validate(_context,company_scope,channel)
    return _view(_setting(ch),ch,owner,company,cfg)


@frappe.whitelist(methods=["POST"])
def configure(company_scope,channel,provider_account,signing_secret,verify_token="",requested=False,confirmation=None):
    probe._admin()
    if confirmation!="CONFIRM_WHATSAPP_ACCOUNT_OWNERSHIP" or type(requested) is not bool:
        frappe.throw("Confirm channel ownership.",frappe.ValidationError)
    with probe._lock():
        ch,owner,company,cfg=drafts._validate(_context,company_scope,channel)
        account=drafts._validate(policy.account,ch.provider,provider_account)
        secret=drafts._validate(policy.secret,signing_secret)
        if ch.provider=="Meta WhatsApp":
            digest=drafts._validate(policy.verification_digest,verify_token)
        else:
            if verify_token:frappe.throw("Meta token does not apply to Twilio.",frappe.ValidationError)
            digest=""
        row=_setting(ch)
        if row and not _current(row,ch,owner,company,cfg):
            frappe.throw("Existing webhook scope is stale; operator review required.",frappe.PermissionError)
        values={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
            "provider_account":account,"signing_secret":secret,"verify_digest":digest,"requested":int(requested),
            "generation":int(row.generation)+1 if row else 1,"changed_by":frappe.session.user,"changed_at":now_datetime()}
        if row:
            row.update(values);row.save(ignore_permissions=True)
        else:
            row=c._insert(SETTING,_name(ch.name),values)
        frappe.db.commit()
        return _view(row,ch,owner,company,cfg)


@frappe.whitelist(methods=["POST"])
def disable(company_scope,channel):
    probe._admin()
    with probe._lock():
        ch,owner,company,cfg=drafts._validate(_context,company_scope,channel)
        row=_setting(ch)
        if row and _current(row,ch,owner,company,cfg):
            frappe.db.set_value(SETTING,row.name,{"requested":0,"generation":int(row.generation)+1,
                "changed_by":frappe.session.user,"changed_at":now_datetime()})
            frappe.db.commit()
        return _view(_setting(ch),ch,owner,company,cfg)


def _resolve(channel):
    ch=c._get(api.CHANNEL,channel)
    ch,owner,company,cfg=_context(ch.company_scope,channel)
    row=_setting(ch)
    if not _effective(row,ch,owner,company,cfg):raise PermissionError("Receive unavailable")
    return row,ch,owner,company,cfg


def _persist(messages,ch,owner,company,cfg,*,callback_generation=0,connection_generation=0):
    pending=[]
    seen={}
    for event in messages:
        name=c.rules.key("connect-inbound",ch.name,event["provider_message_id"])
        digest=rules.fingerprint(event)
        if name in seen:
            if seen[name]!=digest:raise ValueError("Conflicting duplicate in batch")
            continue
        seen[name]=digest
        if frappe.db.exists(MESSAGE,name):
            old=c._get(MESSAGE,name)
            if (old.customer!=owner.name or old.company_scope!=company.name or old.channel!=ch.name
                    or old.configuration!=cfg.name or old.digest!=digest):
                raise ValueError("Conflicting provider message")
            continue
        from . import consent_api
        consent_api.stop(event,ch,owner,company,cfg)
        pending.append((name,digest,event))
    # Hard bound until usage meters and retention are commissioned.
    if pending and frappe.db.count(MESSAGE,{"customer":owner.name})+len(pending)>1000:
        raise ValueError("Receive storage limit reached")
    for name,digest,event in pending:
        c._insert(MESSAGE,name,{**event,"customer":owner.name,"company_scope":company.name,
            "configuration":cfg.name,"configuration_revision":str(cfg.modified),
            "channel":ch.name,"channel_revision":int(ch.revision),"provider":ch.provider,
            "digest":digest,"status":"New","received_at":now_datetime(),
            "extra_callback_generation":callback_generation,"extra_connection_generation":connection_generation})
    frappe.db.commit()


def _response(text,status=200,mimetype="text/plain"):
    return Response(text,status=status,mimetype=mimetype,headers={"Cache-Control":"no-store"})


@frappe.whitelist(allow_guest=True,methods=["GET","POST"])
def receive(**kwargs):
    # Default deny before reading body or looking up account credentials.
    if frappe.conf.get("abenext_connect_whatsapp_receive_verified") is not True:
        return _response("Receive unavailable",403)
    try:
        req=frappe.request
        args=req.args
        channel=args.get("channel")
        if not probe._valid(channel,64) or len(args.getlist("channel"))!=1:raise ValueError("Invalid channel")
        with probe._lock():
            row,ch,owner,company,cfg=_resolve(channel)
            generation=int(row.generation)
            if req.method=="GET":
                if ch.provider!="Meta WhatsApp" or set(args.keys())!={"channel","hub.mode","hub.verify_token","hub.challenge"} or any(len(args.getlist(k))!=1 for k in args.keys()):
                    raise ValueError("Invalid challenge")
                return _response(policy.challenge(args.get("hub.mode"),args.get("hub.verify_token"),args.get("hub.challenge"),row.verify_digest))
            if req.query_string!=("channel="+channel).encode("ascii"):
                raise ValueError("Unexpected query")
            if not req.content_length or req.content_length>policy.MAX_BODY:raise ValueError("Invalid request length")
            secret=row.get_password("signing_secret")
            provider=ch.provider;account=row.provider_account;identity=ch.identity
        raw=req.get_data(cache=True)
        if provider=="Meta WhatsApp" and req.mimetype=="application/json":
            messages=policy.meta(raw,req.headers.get("X-Hub-Signature-256"),secret,account,identity,include_media=True,include_evidence=True)
        elif provider=="Twilio WhatsApp" and req.mimetype=="application/x-www-form-urlencoded":
            if req.headers.get("X-Twilio-Signature-Algorithm") or req.headers.get("X-Twilio-Signing-Key-Sid"):
                raise ValueError("Shared-key signature configuration not supported")
            messages=policy.twilio(raw,req.headers.get("X-Twilio-Signature"),secret,_url(channel),account,identity,include_media=True)
        else:raise ValueError("Unsupported content type")
        with probe._lock():
            row,ch,owner,company,cfg=_resolve(channel)
            if int(row.generation)!=generation or ch.provider!=provider or row.provider_account!=account or ch.identity!=identity:
                raise PermissionError("Channel changed")
            from . import media_api,send_api
            def apply_verified():
                send_api.meta_status([m for m in messages if "status_event" in m],row,ch,owner,company,cfg)
                media_api.persist_receipts([m for m in messages if "media_id" in m],row,ch,owner,company,cfg)
                _persist([m for m in messages if "media_id" not in m and "status_event" not in m],ch,owner,company,cfg)
            if messages:
                licensing.signed_batch(owner,company,ch,cfg,generation,messages,apply_verified)
        return _response("<Response/>",mimetype="text/xml") if provider=="Twilio WhatsApp" else _response("OK")
    except PermissionError:
        frappe.db.rollback()
        return _response("Receive unavailable",403)
    except (ValueError,UnicodeError):
        frappe.db.rollback()
        return _response("Invalid or unsupported event",400)
    except Exception:
        frappe.db.rollback()
        return _response("Receive unavailable",503)


def _view_message(row):
    return {"name":row.name,"provider":row.provider,"reference":row.provider_message_id,
        "channel":row.channel,"sender":row.sender_address,"text":row.message_text,"status":row.status,"recorded_at":str(row.received_at),
        "source":"Verified provider text"}


@frappe.whitelist(methods=["GET"])
def inbox(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    channels=frappe.get_all(api.CHANNEL,filters={"customer":owner.name,"company_scope":company.name,
        "configuration":cfg.name,"configuration_revision":str(cfg.modified)},fields=["name","revision"],limit_page_length=100)
    revisions={row.name:int(row.revision) for row in channels}
    if not revisions:
        return []
    rows=frappe.get_all(MESSAGE,filters={"customer":owner.name,"company_scope":company.name,
        "configuration":cfg.name,"configuration_revision":str(cfg.modified),"channel":["in",list(revisions)]},
        fields=["name"],order_by="creation desc,name desc",limit_page_length=100)
    result=[]
    for item in rows:
        row=frappe.get_doc(MESSAGE,item.name)
        if row.channel in revisions and int(row.channel_revision)==revisions[row.channel]:
            result.append(_view_message(row))
    return result


@frappe.whitelist(methods=["POST"])
def mark_reviewed(company_scope,message):
    probe._admin()
    with probe._lock():
        row=c._get(MESSAGE,message)
        api._bound(row,company_scope)
        ch=c._get(api.CHANNEL,row.channel)
        api._bound(ch,company_scope)
        if int(row.channel_revision)!=int(ch.revision):
            frappe.throw("Channel revision changed.",frappe.ValidationError)
        if row.status=="New":
            frappe.db.set_value(MESSAGE,row.name,{"status":"Reviewed","reviewed_by":frappe.session.user,"reviewed_at":now_datetime()})
            frappe.db.commit()
        return _view_message(frappe.get_doc(MESSAGE,row.name))

"""Signed Meta receipt -> explicit bounded fetch -> isolated scan -> private draft."""
import secrets
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from . import licensing
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.files import storage_api as storage
from abenext_connect.intelligence import draft_api as drafts,approval_policy as rules
from abenext_connect.intelligence.full_extract import scan_original
from abenext_connect.intelligence.ocr_sandbox import sandbox_runner,ScreeningRejected
from . import api,webhook_api as web,media_policy as policy,twilio_transport as twilio

SETTING="Abenext Connect Media Setting"
RECEIPT="Abenext Connect Media Receipt"
FIELDS=("provider_message_id","sender_address","media_id","media_type","content_digest","filename")


def persist_receipts(events,webhook,ch,owner,company,cfg):
    # Called under the signed webhook lock; caller commits atomically with text.
    for event in events:
        name=(c.rules.key("meta-media",ch.name,event["provider_message_id"]) if ch.provider=="Meta WhatsApp" else c.rules.key("twilio-media",ch.name,event["provider_message_id"],event["media_id"]))
        checksum=rules.fingerprint(event)
        if frappe.db.exists(RECEIPT,name):
            old=c._get(RECEIPT,name)
            if old.digest!=checksum or old.customer!=owner.name or old.company_scope!=company.name:
                raise ValueError("Conflicting media receipt")
            continue
        if frappe.db.count(RECEIPT,{"customer":owner.name})>=1000:raise ValueError("Media receipt limit reached")
        c._insert(RECEIPT,name,{**event,"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
            "webhook_generation":int(webhook.generation),"digest":checksum,"status":"Received","received_at":now_datetime()})


def _setting(ch):
    name=c.rules.key("meta-media-setting",ch.name)
    return frappe.get_doc(SETTING,name) if frappe.db.exists(SETTING,name) else None


@frappe.whitelist(methods=["POST"])
def configure(company_scope,channel,access_token,graph_version,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_META_MEDIA_ACCOUNT":frappe.throw("Confirm exact Meta account.",frappe.ValidationError)
    with probe._lock():
        ch,owner,company,cfg=web._context(company_scope,channel)
        if ch.provider!="Meta WhatsApp":frappe.throw("Meta media only.",frappe.ValidationError)
        if not isinstance(access_token,str) or not 16<=len(access_token)<=4096 or any(ord(x)<33 or ord(x)>126 for x in access_token):
            frappe.throw("Invalid media access token.",frappe.ValidationError)
        graph_version=drafts._validate(policy.version,graph_version)
        row=_setting(ch)
        if row:
            api._bound(row,company_scope)
        values={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
            "access_token":access_token,"graph_version":graph_version,"generation":int(row.generation)+1 if row else 1}
        if row:row.update(values);row.save(ignore_permissions=True)
        else:row=c._insert(SETTING,c.rules.key("meta-media-setting",ch.name),values)
        frappe.db.commit()
        return {"configured":True,"download_verified":False}


def _scope(row):
    owner,company,cfg=api._bound(row,row.company_scope)
    ch=c._get(api.CHANNEL,row.channel)
    api._bound(ch,row.company_scope)
    webhook=web._setting(ch);setting=_setting(ch)
    if (ch.provider not in ("Meta WhatsApp","Twilio WhatsApp") or int(row.channel_revision)!=int(ch.revision)
        or not web._current(webhook,ch,owner,company,cfg) or int(row.webhook_generation)!=int(webhook.generation)
        or not web._effective(webhook,ch,owner,company,cfg) or not setting
        or int(setting.channel_revision)!=int(ch.revision)):
        raise ValueError("Media channel is not current and authorized")
    api._bound(setting,row.company_scope)
    if rules.fingerprint({k:row.get(k) for k in FIELDS})!=row.digest:raise ValueError("Media receipt integrity differs")
    for feature in ("connect.whatsapp","connect.chat","connect.documents"):
        guard.require_scope(feature,owner.name,company.name)
    p=storage._policy(owner.name)
    if not(p and p.enabled and storage._operator_ready() and
        all(frappe.conf.get(k) is True for k in (("abenext_connect_meta_media_verified" if ch.provider=="Meta WhatsApp" else "abenext_connect_twilio_media_verified"),"abenext_connect_full_ocr_verified","abenext_connect_ocr_worker_enabled"))):
        raise ValueError("Media download and screening infrastructure not verified")
    return cfg,ch,setting


def _view(row):
    return {"name":row.name,"filename":row.filename,"status":row.status,"draft":row.draft or "","sender":row.sender_address,"provider":frappe.db.get_value(api.CHANNEL,row.channel,"provider")}


@frappe.whitelist(methods=["POST"])
def queue(company_scope,receipt,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_AUTHORIZED_META_MEDIA" and confirmation!="CONFIRM_AUTHORIZED_TWILIO_MEDIA":frappe.throw("Confirm authorized media download.",frappe.ValidationError)
    with probe._lock():
        row=c._get(RECEIPT,receipt)
        api._bound(row,company_scope)
        cfg,ch,setting=drafts._validate(_scope,row)
        if confirmation!=("CONFIRM_AUTHORIZED_META_MEDIA" if ch.provider=="Meta WhatsApp" else "CONFIRM_AUTHORIZED_TWILIO_MEDIA"):
            frappe.throw("Confirm exact provider.",frappe.ValidationError)
        if row.status!="Received":return _view(row)
        if frappe.db.count(RECEIPT,{"status":["in",["Queued","Screening","Interrupted - review"]]})>=3:
            frappe.throw("Media queue limit reached.",frappe.ValidationError)
        token=secrets.token_hex(32)
        frappe.db.set_value(RECEIPT,row.name,{"status":"Queued","token":token,"credential_generation":int(setting.generation)})
        frappe.db.commit()
        try:frappe.enqueue("abenext_connect.communications.media_api.run",queue="long",timeout=120,receipt=row.name,token=token)
        except Exception:
            frappe.db.set_value(RECEIPT,row.name,{"status":"Interrupted - review","token":""});frappe.db.commit()
        return _view(c._get(RECEIPT,row.name))


def _state(receipt,token,status):
    row=c._get(RECEIPT,receipt)
    if row.status!=status or row.token!=token:raise ValueError("Media job fence changed")
    cfg,ch,setting=_scope(row)
    if int(row.credential_generation)!=int(setting.generation):raise ValueError("Credential changed")
    return row,cfg,ch,setting


def run(receipt,token):
    if not probe._valid(receipt,64) or not probe._valid(token,64):return
    try:
        with probe._lock():
            row,cfg,ch,setting=_state(receipt,token,"Queued")
            values={k:row.get(k) for k in FIELDS}
            credential=setting.get_password("access_token")
            graph_version=setting.graph_version;phone=ch.identity
            provider=ch.provider;account=web._setting(ch).provider_account;key=setting.api_key_sid
            frappe.db.set_value(RECEIPT,row.name,"status","Screening");frappe.db.commit()
            owner,company,cfg=api._bound(row,row.company_scope)
            name,mime,raw,digest=licensing.receive(owner,company,ch,cfg,"media-download",
                {"receipt":row.name,"digest":row.digest,"credential_generation":int(setting.generation)},
                lambda:(policy.download(values,phone,graph_version,credential) if provider=="Meta WhatsApp" else twilio.download(values,account,phone,key,credential)),
                operation_id=c.rules.key("whatsapp-media-download-v2",row.name))
        scan_original(raw,runner=sandbox_runner)
        with probe._lock():
            row,cfg,ch,setting=_state(receipt,token,"Screening")
            if (ch.provider=="Meta WhatsApp" and digest!=row.content_digest) or mime!=row.media_type:raise ValueError("Media changed")
            if ch.provider=="Twilio WhatsApp" and row.content_digest!="not-provided":raise ValueError("Twilio receipt integrity differs")
            doc=drafts.persist_original(cfg,name,mime,raw,digest)
            if doc.storage_customer!=row.customer or doc.storage_company!=row.company_scope:raise ValueError("Private storage required")
            frappe.db.set_value(RECEIPT,row.name,{"status":"Imported","token":"","draft":doc.name});frappe.db.commit()
    except Exception as exc:
        frappe.db.rollback()
        with probe._lock():
            row=c._get(RECEIPT,receipt)
            if row.token==token and row.status in ("Queued","Screening"):
                frappe.db.set_value(RECEIPT,row.name,{"status":"Rejected" if isinstance(exc,ScreeningRejected) else "Interrupted - review","token":""})
                frappe.db.commit()


@frappe.whitelist(methods=["GET"])
def history(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    return [_view(c._get(RECEIPT,r.name)) for r in frappe.get_all(RECEIPT,filters={
        "customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
        "configuration_revision":str(cfg.modified)},fields=["name"],limit_page_length=100,order_by="creation desc")]


@frappe.whitelist(methods=["POST"])
def configure_twilio(company_scope,channel,api_key_sid,api_key_secret,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_TWILIO_MEDIA_ACCOUNT":frappe.throw("Confirm exact Twilio account.",frappe.ValidationError)
    with probe._lock():
        ch,owner,company,cfg=web._context(company_scope,channel)
        if ch.provider!="Twilio WhatsApp":frappe.throw("Select Twilio channel.",frappe.ValidationError)
        drafts._validate(twilio.sid,api_key_sid,"SK")
        if not isinstance(api_key_secret,str) or not 16<=len(api_key_secret)<=256 or any(ord(x)<33 or ord(x)>126 for x in api_key_secret):
            frappe.throw("Invalid API key secret.",frappe.ValidationError)
        row=_setting(ch)
        if row:api._bound(row,company_scope)
        values={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
            "api_key_sid":api_key_sid,"access_token":api_key_secret,"graph_version":"",
            "generation":int(row.generation)+1 if row else 1}
        if row:row.update(values);row.save(ignore_permissions=True)
        else:c._insert(SETTING,c.rules.key("meta-media-setting",ch.name),values)
        frappe.db.commit()
        return {"configured":True,"download_verified":False}

"""Gated authenticated callbacks for four additional providers.
Gupshup public ingress is intentionally unsupported until its trusted ingress
contract and app-to-number binding are verified. No media or automatic send.
"""
import hashlib
import json
import re
import time
import frappe
from frappe.utils import now_datetime
from werkzeug.wrappers import Response
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from . import licensing
from abenext_connect.finance import desktop_probe as probe,desktop_probe_protocol as protocol
from . import api,provider_connection_api as connections,extra_inbound as policy,webhook_api as web

SETTING="Abenext Connect Extra Callback"
NONCE="Abenext Connect Callback Nonce"
SUPPORTED=("360dialog WhatsApp","Infobip WhatsApp","Vonage WhatsApp","Sinch WhatsApp")
BASIC=("360dialog WhatsApp","Infobip WhatsApp")

def _context(company_scope,channel):
    ch,owner,company,cfg,_,conn=connections._context(company_scope,channel)
    if ch.provider not in SUPPORTED or not conn:raise ValueError("Current supported provider connection required")
    name=c.rules.key("extra-callback",ch.name)
    row=frappe.get_doc(SETTING,name) if frappe.db.exists(SETTING,name) else None
    if row:
        api._bound(row,company_scope)
        if row.channel!=ch.name or int(row.channel_revision)!=int(ch.revision):raise ValueError("Callback scope changed")
    return ch,owner,company,cfg,conn,name,row

def _current(row,conn):
    return bool(row and int(row.connection_generation)==int(conn.generation))

def _view(ch,conn,row):
    return {"callback_url":protocol.site_origin(frappe.conf.get("host_name"),frappe.local.site)+"/api/method/abenext_connect.communications.extra_receive_api.receive?channel="+ch.name,
        "configured":_current(row,conn),"requested":bool(_current(row,conn) and row.requested),
        "callback_user":row.callback_user if _current(row,conn) else "",
        "generation":int(row.generation) if row else 0,"live_verified":False}

@frappe.whitelist(methods=["GET"])
def status(company_scope,channel):
    probe._admin()
    ch,_,_,_,conn,_,row=_context(company_scope,channel)
    return _view(ch,conn,row)

@frappe.whitelist(methods=["POST"])
def configure(company_scope,channel,callback_user,signing_secret,requested,expected_generation,confirmation):
    probe._admin()
    if type(requested) is not bool or confirmation!="CONFIRM_PROVIDER_CALLBACK_OWNERSHIP":raise ValueError("Confirm provider callback")
    with probe._lock():
        ch,owner,company,cfg,conn,name,row=_context(company_scope,channel)
        if type(expected_generation) is not int or expected_generation!=(int(row.generation) if row else 0):raise ValueError("Reload callback settings")
        if len(policy.config.secret(signing_secret))<32:raise ValueError("Use separate strong callback secret")
        if ch.provider in BASIC:
            if not isinstance(callback_user,str) or not re.fullmatch(r"[A-Za-z0-9_-]{8,64}",callback_user):raise ValueError("Basic callback username required")
        elif callback_user:raise ValueError("Username not used by signed callback")
        values={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
            "connection_generation":int(conn.generation),"generation":expected_generation+1,"callback_user":callback_user,
            "signing_secret":signing_secret,"requested":int(requested)}
        if row:row.update(values);row.save(ignore_permissions=True)
        else:c._insert(SETTING,name,values)
        frappe.db.commit()
        return _view(ch,conn,frappe.get_doc(SETTING,name))

def _gate(ch,owner,company,conn,row):
    if not _current(row,conn) or not row.requested:raise PermissionError("Callback disabled")
    for feature in ("connect.whatsapp","connect.chat"):guard.require_scope(feature,owner.name,company.name)
    verified=frappe.conf.get("abenext_connect_extra_receive_verified_channels")
    if frappe.conf.get("abenext_connect_extra_receive_verified") is not True or not isinstance(verified,list) or ch.name not in verified:raise PermissionError("Ingress and sender binding not verified")

def _response(status):
    return Response("OK" if status==200 else "Callback unavailable",status=status,headers={"Cache-Control":"no-store"},mimetype="text/plain")

@frappe.whitelist(allow_guest=True,methods=["POST"])
def receive(**kwargs):
    if frappe.conf.get("abenext_connect_extra_receive_verified") is not True:return _response(403)
    try:
        req=frappe.request;channel=req.args.get("channel","")
        if not probe._valid(channel,64) or req.query_string!=("channel="+channel).encode("ascii") or req.mimetype!="application/json" or not req.content_length or req.content_length>65536:return _response(400)
        with probe._lock():
            ch=c._get(api.CHANNEL,channel)
            ch,owner,company,cfg,conn,_,row=_context(ch.company_scope,channel)
            _gate(ch,owner,company,conn,row)
            generation=int(row.generation);connection_generation=int(conn.generation)
            secret=row.get_password("signing_secret");user=row.callback_user or ""
            settings=json.loads(conn.settings_json);provider=ch.provider;sender=ch.identity
        raw=req.get_data(cache=True);nonce=None
        if provider in BASIC:payload=policy.basic(raw,req.headers.get("Authorization"),user,secret)
        elif provider=="Vonage WhatsApp":payload,nonce=policy.vonage(raw,req.headers.get("Authorization"),settings,secret,int(time.time()))
        elif provider=="Sinch WhatsApp":payload,nonce=policy.sinch(raw,req.headers,secret,int(time.time()))
        else:return _response(403)
        events=policy.normalize(provider,payload,sender,settings)
        with probe._lock():
            ch,owner,company,cfg,conn,_,row=_context(ch.company_scope,channel)
            _gate(ch,owner,company,conn,row)
            if int(row.generation)!=generation or int(conn.generation)!=connection_generation or ch.provider!=provider or ch.identity!=sender:raise PermissionError("Callback changed")
            if nonce:
                key=c.rules.key("extra-callback-nonce",ch.name,nonce)
                digest=hashlib.sha256(raw).hexdigest()
                if frappe.db.exists(NONCE,key):
                    old=c._get(NONCE,key)
                    if old.body_digest!=digest or old.channel!=ch.name:raise PermissionError("Conflicting replay")
                    return _response(200)
                if frappe.db.count(NONCE,{"customer":owner.name})>=2000:raise ValueError("Replay store limit reached")
            from . import extra_send_api
            def apply_verified():
                if nonce:
                    c._insert(NONCE,key,{"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
                        "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
                        "body_digest":digest,"received_at":now_datetime()})
                extra_send_api.status_events([x for x in events if "status_event" in x],ch,owner,company,cfg,conn,row)
                web._persist([x for x in events if "status_event" not in x],ch,owner,company,cfg,
                    callback_generation=generation,connection_generation=connection_generation)
            # Never write a nonce before the grant is durable. Preserve exact
            # callback generation, provider connection and payload binding.
            evidence=hashlib.sha256(raw).hexdigest()
            licensing.receive(owner,company,ch,cfg,"extra-signed-inbound",
                {"generation":generation,"connection_generation":connection_generation,"body_digest":evidence},
                apply_verified,operation_id=c.rules.key("extra-receive-v2",ch.name,generation,connection_generation,evidence),
                duplicate=True)
        return _response(200)
    except PermissionError:
        frappe.db.rollback();return _response(403)
    except (ValueError,TypeError,AttributeError,UnicodeError):
        frappe.db.rollback();return _response(400)
    except Exception:
        frappe.db.rollback();return _response(503)

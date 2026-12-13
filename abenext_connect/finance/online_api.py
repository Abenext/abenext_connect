"""Administrator-only Online OAuth and manual read-only master capture.

An OAuth accounting grant can technically permit writes; this adapter only
uses fixed read endpoints. Not a commercial entitlement or posting grant.
"""
import hashlib
import json
import secrets
import time
import frappe
from frappe.utils import now_datetime
from . import desktop_probe as probe
from . import online_protocol as q
from .desktop_probe_protocol import site_origin
from abenext_connect import customer_api as customers
from abenext_connect.customer_scope import key
from abenext_connect.licensing_v2 import guard, usage, client as licensing_client

DOCTYPE="Abenext Connect Online Connection"
SNAPSHOT="Abenext Connect Online Snapshot"
PREFIX="abenext_connect:online:"
TTL=900


def _context(configuration):
    probe._admin()
    cfg=frappe.get_doc(probe.DOCTYPE,configuration)
    if cfg.provider!="Online":
        frappe.throw("Select an Online company configuration.",frappe.ValidationError)
    company=customers._active(customers._get(customers.COMPANY,key("company",cfg.name)))
    owner=customers._active(customers._get(customers.CUSTOMER,company.customer))
    if company.configuration!=cfg.name:
        frappe.throw("Invalid company scope.",frappe.PermissionError)
    return cfg,company,owner


def _name(cfg):
    return key("online",cfg.name)


def _redirect():
    return site_origin(frappe.conf.get("host_name"),frappe.local.site)+q.CALLBACK


def _doc(cfg,company,owner):
    row=frappe.get_doc(DOCTYPE,_name(cfg))
    if (row.configuration!=cfg.name or row.company_scope!=company.name or row.customer!=owner.name
            or row.configuration_revision!=str(cfg.modified)):
        frappe.throw("Online configuration changed; configure again.",frappe.ValidationError)
    return row


def _view(row):
    return {"configured":True,"environment":row.environment,"realm_id":row.realm_id,
            "client_id":row.client_id,"connected":bool(row.authorized),"company_name":row.verified_name,
            "status":row.connection_status,"redirect_uri":_redirect(),"posting_enabled":False}


def _fail():
    frappe.throw("QuickBooks Online operation failed; verify authorization, company and API configuration.",frappe.ValidationError)


@frappe.whitelist(methods=["GET"])
def status(configuration):
    cfg,company,owner=_context(configuration)
    if not frappe.db.exists(DOCTYPE,_name(cfg)):
        return {"configured":False,"connected":False,"redirect_uri":_redirect(),"status":"Not configured"}
    return _view(_doc(cfg,company,owner))


@frappe.whitelist(methods=["POST"])
def configure(configuration,environment,realm_id,client_id,client_secret,confirmation):
    if confirmation!="AUTHORIZED_ONLINE_READ":
        frappe.throw("Confirm read-only application access.",frappe.ValidationError)
    try:
        q.base(environment,realm_id);q.credential(client_id);q.credential(client_secret)
    except ValueError:
        _fail()
    with probe._lock():
        cfg,company,owner=_context(configuration)
        name=_name(cfg)
        # Disallow duplicate realm ownership in this installation.
        if frappe.db.exists(DOCTYPE,{"environment":environment,"realm_id":realm_id,"name":["!=",name]}):
            frappe.throw("This realm is already assigned to another configuration.",frappe.PermissionError)
        values={"configuration":cfg.name,"customer":owner.name,"company_scope":company.name,
            "configuration_revision":str(cfg.modified),"environment":environment,"realm_id":realm_id,
            "client_id":client_id,"client_secret":client_secret,"access_token":"","refresh_token":"",
            "expires_epoch":"","authorized":0,"verified_name":"","connection_generation":secrets.token_hex(16),
            "connection_status":"Authorization required"}
        if frappe.db.exists(DOCTYPE,name):
            row=frappe.get_doc(DOCTYPE,name)
            # A realm change requires a new company configuration; do not mix histories.
            if row.realm_id!=realm_id or row.environment!=environment:
                frappe.throw("Use a new company configuration for a different realm or environment.",frappe.ValidationError)
            row.update(values);row.save(ignore_permissions=True)
        else:
            row=customers._insert(DOCTYPE,name,values)
        frappe.db.commit()
        return _view(row)


@frappe.whitelist(methods=["POST"])
def connect(configuration):
    with probe._lock():
        cfg,company,owner=_context(configuration)
        row=_doc(cfg,company,owner)
        guard.require_scope("connect.finance",owner.name,company.name)
        state=secrets.token_hex(32)
        cache=probe._cache()
        old=cache.get_value(PREFIX+row.name+":active")
        if old:cache.delete_value(PREFIX+"state:"+old)
        cache.set_value(PREFIX+"state:"+state,{"configuration":cfg.name,"generation":row.connection_generation,
            "actor":frappe.session.user},expires_in_sec=600)
        cache.set_value(PREFIX+row.name+":active",state,expires_in_sec=600)
        return {"authorize_url":q.authorize(row.client_id,_redirect(),state)}


@frappe.whitelist(methods=["GET"])
def callback():
    probe._admin()
    state=frappe.request.args.get("state","")
    if not probe._valid(state,64):
        _fail()
    with probe._lock():
        cache=probe._cache()
        saved=cache.get_value(PREFIX+"state:"+state)
        if not saved or saved["actor"]!=frappe.session.user:
            _fail()
        cfg,company,owner=_context(saved["configuration"])
        row=_doc(cfg,company,owner)
        if cache.get_value(PREFIX+row.name+":active")!=state or saved["generation"]!=row.connection_generation:
            _fail()
        cache.delete_value(PREFIX+"state:"+state)
        cache.delete_value(PREFIX+row.name+":active")
        try:
            code=q.callback_params(frappe.request.query_string,state,row.realm_id)
            def exchange_and_verify():
                access,refresh,expiry=q.exchange(row.client_id,row.get_password("client_secret"),code,_redirect())
                actual=q.company_info(row.environment,row.realm_id,access,cfg.company_hint)
                return access,refresh,expiry,actual
            access,refresh,expiry,actual=usage.execute(customer=owner.name,company_scope=company.name,
                feature="connect.finance",action="sync",operation_id=key("online-oauth-v2",state),
                payload={"configuration":cfg.name,"revision":str(cfg.modified),"generation":row.connection_generation,
                         "realm":row.realm_id,"environment":row.environment},invoke=exchange_and_verify)
            guard.require_scope("connect.finance",owner.name,company.name)
        except Exception:
            frappe.db.rollback()
            _fail()
        row.update({"access_token":access,"refresh_token":refresh,"expires_epoch":str(int(time.time())+expiry),
            "authorized":1,"verified_name":actual,"connection_status":"Company verified",
            "connection_generation":secrets.token_hex(16)})
        row.save(ignore_permissions=True);frappe.db.commit()
    frappe.local.response["type"]="redirect"
    frappe.local.response["location"]="/connect-online?configuration="+cfg.name


def _access(row):
    if not row.authorized:
        _fail()
    if float(row.expires_epoch or 0)>time.time()+60:
        return row.get_password("access_token")
    access,refresh,expiry=q.refresh(row.client_id,row.get_password("client_secret"),row.get_password("refresh_token"))
    row.update({"access_token":access,"refresh_token":refresh,"expires_epoch":str(int(time.time())+expiry)})
    row.save(ignore_permissions=True)
    # Rotated refresh token must be durable before next API call.
    frappe.db.commit()
    return access


@frappe.whitelist(methods=["POST"])
def disconnect(configuration):
    with probe._lock():
        cfg,company,owner=_context(configuration)
        row=_doc(cfg,company,owner)
        cache=probe._cache();old=cache.get_value(PREFIX+row.name+":active")
        if old:cache.delete_value(PREFIX+"state:"+old)
        cache.delete_value(PREFIX+row.name+":active")
        row.update({"authorized":0,"access_token":"","refresh_token":"","expires_epoch":"","verified_name":"",
            "connection_generation":secrets.token_hex(16),"connection_status":"Disconnected locally"})
        row.save(ignore_permissions=True);frappe.db.commit()
    return {"connected":False,"status":"Disconnected locally; revoke Intuit consent separately."}


def _capture_view(state):
    return {"capture":state["capture"],"records":len(state["rows"]),"done":state["done"],
        "current_kind":None if state["done"] else state["kinds"][state["index"]],
        "snapshot":state.get("snapshot"),"posting_enabled":False}


@frappe.whitelist(methods=["POST"])
def begin_capture(configuration):
    guard.require_write("connect.finance")
    with probe._lock():
        cfg,company,owner=_context(configuration)
        row=_doc(cfg,company,owner)
        if not row.authorized:
            _fail()
        kinds=[kind for kind,field in zip(q.KINDS,("sync_customers","sync_vendors","sync_accounts","sync_items")) if cfg.get(field)]
        if not kinds:
            _fail()
        capture=secrets.token_hex(32)
        state={"capture":capture,"configuration":cfg.name,"generation":row.connection_generation,
            "revision":str(cfg.modified),"actor":frappe.session.user,"kinds":kinds,
            "index":0,"start":1,"rows":[],"done":False}
        probe._cache().set_value(PREFIX+"capture:"+row.name,state,expires_in_sec=TTL)
        return _capture_view(state)


@frappe.whitelist(methods=["POST"])
def capture_page(configuration,capture):
    guard.require_write("connect.finance")
    if not probe._valid(capture,64):
        _fail()
    with probe._lock():
        cfg,company,owner=_context(configuration)
        row=_doc(cfg,company,owner)
        cache=probe._cache();cache_key=PREFIX+"capture:"+row.name
        state=cache.get_value(cache_key)
        if (not state or state["capture"]!=capture or state["actor"]!=frappe.session.user
                or state["generation"]!=row.connection_generation or state["revision"]!=str(cfg.modified)
                or not row.authorized):
            _fail()
        if state["done"]:
            return _capture_view(state)
        kind=state["kinds"][state["index"]]
        start=state["start"]
        # One stable ID per capture page. Only a never-started reservation may
        # be renewed; a lost provider response must not be blindly repeated.
        operation=key("online-capture-page-v2",cfg.name,capture,kind,start)
        payload={"capture":capture,"configuration":cfg.name,"revision":state["revision"],
                 "generation":state["generation"],"environment":row.environment,
                 "realm":row.realm_id,"kind":kind,"start":start}
        def read_page():
            # Token rotation is part of this authorized logical page operation.
            bearer=_access(row)
            return q.page(row.environment,row.realm_id,bearer,kind,start)
        try:
            rows=usage.execute(customer=owner.name,company_scope=company.name,
                feature="connect.finance",action="sync",operation_id=operation,
                payload=payload,invoke=read_page)
            q.append_page(state,rows)
        except licensing_client.ClientError:
            # Keep the same page/operation identity. A subsequent attempt can
            # renew only a never-started grant; Started/Held/Settled cannot run.
            frappe.throw("Central authorization unavailable or page requires reconciliation. Do not repeat an uncertain provider operation.",frappe.PermissionError)
        except Exception:
            cache.delete_value(cache_key)
            frappe.throw("Capture interrupted; provider outcome requires review. No automatic retry.",frappe.ValidationError)
        guard.require_write("connect.finance")
        if str(frappe.db.get_value(probe.DOCTYPE,cfg.name,"modified"))!=state["revision"]:
            cache.delete_value(cache_key);_fail()
        if state["done"]:
            data=q.canonical(state["rows"])
            name=key("online-snapshot",cfg.name,row.environment,row.realm_id,capture)
            if not frappe.db.exists(SNAPSHOT,name):
                customers._insert(SNAPSHOT,name,{"configuration":cfg.name,"customer":owner.name,
                    "company_scope":company.name,"configuration_revision":state["revision"],
                    "environment":row.environment,"realm_id":row.realm_id,"content_digest":hashlib.sha256(data).hexdigest(),
                    "row_count":len(state["rows"]),"counts_json":json.dumps({kind:sum(r["kind"]==kind for r in state["rows"]) for kind in state["kinds"]}),
                    "rows_json":data.decode(),"captured_at":now_datetime()})
                frappe.db.commit()
            state["snapshot"]=name
        cache.set_value(cache_key,state,expires_in_sec=TTL)
        return _capture_view(state)


@frappe.whitelist(methods=["GET"])
def snapshots(configuration):
    cfg,company,owner=_context(configuration)
    row=_doc(cfg,company,owner)
    result=frappe.get_all(SNAPSHOT,filters={"configuration":cfg.name,"customer":owner.name,
        "company_scope":company.name,"environment":row.environment,"realm_id":row.realm_id,
        "configuration_revision":str(cfg.modified)},fields=["name","row_count","counts_json","captured_at","content_digest"],
        order_by="creation desc",limit_page_length=20)
    return [{"name":r.name,"total":r.row_count,"counts":json.loads(r.counts_json),"captured_at":str(r.captured_at),"digest":r.content_digest} for r in result]

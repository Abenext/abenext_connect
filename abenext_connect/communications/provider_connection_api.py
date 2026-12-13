"""Scoped setup and explicit read-only provider access test."""
import json
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.licensing_v2 import guard
from . import licensing
from abenext_connect.finance import desktop_probe as probe
from . import api,provider_connection as policy

DOCTYPE="Abenext Connect Provider Connection"

def _context(company_scope,channel):
    ch=c._get(api.CHANNEL,channel)
    owner,company,cfg=api._bound(ch,company_scope)
    if ch.provider not in policy.FIELDS:raise ValueError("Choose an additional provider")
    name=c.rules.key("provider-connection",ch.name)
    row=frappe.get_doc(DOCTYPE,name) if frappe.db.exists(DOCTYPE,name) else None
    if row:
        api._bound(row,company_scope)
        if row.provider!=ch.provider or row.channel!=ch.name or int(row.channel_revision)!=int(ch.revision):
            raise ValueError("Connection scope changed")
    return ch,owner,company,cfg,name,row

def _view(ch,row):
    return {"provider":ch.provider,"fields":[{"name":k,"label":policy.LABELS[k]} for k in policy.FIELDS[ch.provider]],
        "settings":json.loads(row.settings_json) if row else {},"generation":int(row.generation) if row else 0,
        "configured":bool(row),"last_check":row.check_status or "" if row else "",
        "checked_at":str(row.checked_at or "") if row else "",
        "send_enabled":False,"receive_enabled":False}

@frappe.whitelist(methods=["GET"])
def load(company_scope,channel):
    probe._admin()
    ch,_,_,_,_,row=_context(company_scope,channel)
    return _view(ch,row)

@frappe.whitelist(methods=["POST"])
def save(company_scope,channel,settings,credential,expected_generation,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_PROVIDER_ACCOUNT_OWNERSHIP":raise ValueError("Confirm account ownership")
    with probe._lock():
        ch,owner,company,cfg,name,row=_context(company_scope,channel)
        if type(expected_generation) is not int or expected_generation!=(int(row.generation) if row else 0):
            raise ValueError("Configuration changed; reload")
        settings=policy.normalize(ch.provider,settings);credential=policy.secret(credential)
        values={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
            "provider":ch.provider,"settings_json":json.dumps(settings),"credential":credential,
            "generation":expected_generation+1,"check_status":"Not tested","checked_at":None}
        if row:row.update(values);row.save(ignore_permissions=True)
        else:c._insert(DOCTYPE,name,values)
        frappe.db.commit()
        return _view(ch,frappe.get_doc(DOCTYPE,name))

def _gate(owner,company):
    guard.require_scope("connect.whatsapp",owner.name,company.name)
    if frappe.conf.get("abenext_connect_additional_provider_read_verified") is not True:
        raise ValueError("Provider diagnostic infrastructure not verified")

@frappe.whitelist(methods=["POST"])
def test_connection(company_scope,channel,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_READ_ONLY_PROVIDER_CHECK":raise ValueError("Confirm read-only check")
    with probe._lock():
        ch,owner,company,cfg,name,row=_context(company_scope,channel)
        if not row:raise ValueError("Save credentials first")
        _gate(owner,company)
        generation=int(row.generation);provider=ch.provider;identity=ch.identity
        settings=json.loads(row.settings_json);credential=row.get_password("credential")
        try:status=licensing.receive(owner,company,ch,cfg,"connection-check",{"generation":generation},
            lambda:policy.check(provider,identity,settings,credential))
        except (ValueError,OSError):status="Provider access not confirmed"
    with probe._lock():
        ch,owner,company,cfg,name,row=_context(company_scope,channel)
        _gate(owner,company)
        if not row or int(row.generation)!=generation or ch.provider!=provider or ch.identity!=identity:
            raise ValueError("Configuration changed during check")
        frappe.db.set_value(DOCTYPE,row.name,{"check_status":status,"checked_at":now_datetime()})
        frappe.db.commit()
        return _view(ch,frappe.get_doc(DOCTYPE,row.name))

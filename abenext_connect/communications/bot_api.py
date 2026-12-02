"""Administrator-owned bot configuration and stateless fictional preview."""
import json
import frappe
from frappe.utils import now_datetime
from abenext_connect import customer_api as c
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import draft_api as drafts
from . import api,policy,bot_policy as bot

DOCTYPE="Abenext Connect WhatsApp Bot"


def _context(company_scope,channel):
    ch=c._get(api.CHANNEL,channel)
    owner,company,cfg=api._bound(ch,company_scope)
    if ch.provider not in policy.WHATSAPP_PROVIDERS:
        frappe.throw("Select a WhatsApp channel.",frappe.ValidationError)
    name=c.rules.key("whatsapp-bot",ch.name)
    row=frappe.get_doc(DOCTYPE,name) if frappe.db.exists(DOCTYPE,name) else None
    if row:
        api._bound(row,company_scope)
        if row.channel!=ch.name or int(row.channel_revision)!=int(ch.revision):
            frappe.throw("Bot channel revision changed.",frappe.PermissionError)
    return ch,owner,company,cfg,name,row


def _view(row):
    return {"revision":int(row.revision) if row else 0,
            "settings":bot.normalize(json.loads(row.settings_json)) if row else bot.normalize(bot.DEFAULT),
            "dispatch_enabled":False,"live_enabled":False}


@frappe.whitelist(methods=["GET"])
def load(company_scope,channel):
    probe._admin()
    return _view(_context(company_scope,channel)[-1])


@frappe.whitelist(methods=["POST"])
def save(company_scope,channel,settings,expected_revision):
    probe._admin()
    with probe._lock():
        ch,owner,company,cfg,name,row=_context(company_scope,channel)
        if type(expected_revision) is not int or expected_revision!=(int(row.revision) if row else 0):
            frappe.throw("Bot settings changed. Reload before saving.",frappe.ValidationError)
        clean=drafts._validate(bot.normalize,settings)
        values={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
                "configuration_revision":str(cfg.modified),"channel":ch.name,"channel_revision":int(ch.revision),
                "revision":expected_revision+1,"settings_json":json.dumps(clean,ensure_ascii=False),
                "changed_by":frappe.session.user,"changed_at":now_datetime()}
        if row:
            frappe.db.set_value(DOCTYPE,row.name,values)
        else:c._insert(DOCTYPE,name,values)
        frappe.db.commit()
        return _view(c._get(DOCTYPE,name))


@frappe.whitelist(methods=["POST"])
def simulate(company_scope,channel,message,opted_out=False,handed_over=False):
    probe._admin()
    row=_context(company_scope,channel)[-1]
    settings=_view(row)["settings"]
    return drafts._validate(bot.preview,settings,message,opted_out,handed_over)

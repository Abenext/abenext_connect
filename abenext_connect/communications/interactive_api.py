"""Administrator-only previews, never dispatches templates or buttons."""
import frappe
from abenext_connect.licensing_v2 import guard
from . import licensing
from abenext_connect.finance import desktop_probe as probe
from . import api,webhook_api as web,media_api,interactive_policy as policy

@frappe.whitelist(methods=["POST"])
def preview_buttons(company_scope,channel,body,options):
    probe._admin()
    ch=api._bound(frappe.get_doc(api.CHANNEL,channel),company_scope)
    # Use an explicitly fictional E.164 recipient; no real address accepted.
    return {"payload":policy.buttons("+12025550101",body,options),"dispatch_enabled":False,"mode":"Fictional preview"}

@frappe.whitelist(methods=["POST"])
def check_template(company_scope,channel,name,language,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_META_TEMPLATE_LOOKUP":raise ValueError("Confirm read-only template check")
    with probe._lock():
        ch,owner,company,cfg=web._context(company_scope,channel)
        if ch.provider!="Meta WhatsApp":raise ValueError("Meta channel required")
        guard.require_scope("connect.whatsapp",owner.name,company.name)
        if frappe.conf.get("abenext_connect_meta_template_read_verified") is not True:raise ValueError("Template lookup not verified")
        webhook=web._setting(ch);credential=media_api._setting(ch)
        if not web._current(webhook,ch,owner,company,cfg) or not credential:raise ValueError("Current account setup required")
        api._bound(credential,company_scope)
        if credential.channel!=ch.name or int(credential.channel_revision)!=int(ch.revision):raise ValueError("Credential scope differs")
        proof=licensing.receive(owner,company,ch,cfg,"template-lookup",
            {"name":name,"language":language,"generation":int(credential.generation)},
            lambda:policy.lookup(webhook.provider_account,credential.graph_version,name,language,credential.get_password("access_token")))
        return {"template":proof,"payload":policy.template("+12025550101",proof),"dispatch_enabled":False,"mode":"Provider-approved template preview only"}

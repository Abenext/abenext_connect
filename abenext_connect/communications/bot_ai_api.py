"""Channel-specific public FAQ and fictional AI handoff rehearsal."""
import json
import frappe
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import draft_api as drafts
from . import bot_api,bot_ai_policy as policy

def _view(row):
    return {"revision":int(row.knowledge_revision or 0) if row else 0,
        "knowledge":policy.normalize(json.loads(row.knowledge_json or "[]")) if row else [],
        "ai_enabled":False,"reason":"Approved central AI task, scoped grant and usage metering required"}

@frappe.whitelist(methods=["GET"])
def load(company_scope,channel):
    probe._admin()
    return _view(bot_api._context(company_scope,channel)[-1])

@frappe.whitelist(methods=["POST"])
def save(company_scope,channel,knowledge,expected_revision,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_PUBLIC_FAQ_ONLY":raise ValueError("Confirm public business FAQ only")
    with probe._lock():
        row=bot_api._context(company_scope,channel)[-1]
        if not row:raise ValueError("Save bot settings first")
        if type(expected_revision) is not int or expected_revision!=int(row.knowledge_revision or 0):raise ValueError("Knowledge changed; reload")
        clean=drafts._validate(policy.normalize,knowledge)
        frappe.db.set_value(bot_api.DOCTYPE,row.name,{"knowledge_json":json.dumps(clean,ensure_ascii=False),"knowledge_revision":expected_revision+1})
        frappe.db.commit()
        return _view(frappe.get_doc(bot_api.DOCTYPE,row.name))

@frappe.whitelist(methods=["POST"])
def preview(company_scope,channel,message,opted_out=False,handed_over=False,confirmation=None):
    probe._admin()
    if confirmation!="FICTIONAL_LOCAL_BOT_TEST":raise ValueError("Use fictional input only")
    row=bot_api._context(company_scope,channel)[-1]
    return drafts._validate(policy.preview,bot_api._view(row)["settings"],_view(row)["knowledge"],message,opted_out,handed_over)

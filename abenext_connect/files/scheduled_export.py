"""Explicit per-plan one-shot scheduled test-folder export; no overwrite/retry."""
import time
import frappe
from abenext_connect import entitlements,customer_api as c
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.sync import store
from . import sharefile_sync_api as sync,sharefile_import_api as imports,sharefile_schedule_policy as policy
from abenext_connect.licensing_v2 import guard

def _policy(row):
    cfg,company,connection=sync._context(row.configuration)
    rule=frappe.get_doc(sync.POLICY,c.rules.key("sharefile-sync",company.name))
    if (row.customer!=company.customer or row.company_scope!=company.name or row.scope_key!=imports._scope(connection)
        or rule.customer!=row.customer or rule.company_scope!=row.company_scope or rule.configuration!=cfg.name
        or rule.scope_key!=row.scope_key or not rule.requested or rule.direction not in ("Export only","Two-way")
        or rule.frequency not in policy.INTERVALS or not policy.INTERVALS[rule.frequency]):
        raise ValueError("Current export policy required")
    digest=c.rules.key(rule.name,str(rule.modified),rule.scope_key,rule.direction,rule.frequency)
    return rule,digest

def _gate(row):
    if frappe.conf.get("abenext_connect_sharefile_scheduled_export_verified") is not True:
        raise ValueError("Scheduled test export not verified")
    if row.auto_actor!="Administrator" or not frappe.db.get_value("User",row.auto_actor,"enabled"):
        raise ValueError("Schedule owner unavailable")
    for feature in ("connect.files","connect.automation"):
        entitlements.require_scoped(feature,row.customer,row.company_scope)
    _,digest=_policy(row)
    if digest!=row.auto_policy_digest:raise ValueError("Export policy changed")

@frappe.whitelist(methods=["POST"])
def request(plan,confirmation):
    probe._admin()
    if confirmation!="SCHEDULE_ONE_APPROVED_TEST_UPLOAD":raise ValueError("Confirm one approved test upload")
    with probe._lock():
        row=c._get(sync.PLAN,plan)
        rule,digest=_policy(row)
        if row.auto_state in ("Running","Complete","Interrupted - review") or frappe.db.get_value(store.DOCTYPE,row.operation_key,"state")!="Pending":
            raise ValueError("Existing operation requires review")
        due=int(time.time())+policy.INTERVALS[rule.frequency]*60
        frappe.db.set_value(sync.PLAN,row.name,{"auto_state":"Requested","auto_due":str(due),
            "auto_actor":frappe.session.user,"auto_policy_digest":digest})
        frappe.db.commit()
        return {"requested":True,"effective":False,"due_epoch":due,"note":"Central activation remains gated"}

@frappe.whitelist(methods=["POST"])
def cancel(plan):
    probe._admin()
    with probe._lock():
        row=c._get(sync.PLAN,plan);_policy(row)
        if row.auto_state!="Requested":raise ValueError("Only requested plan can be cancelled")
        frappe.db.set_value(sync.PLAN,row.name,"auto_state","Cancelled");frappe.db.commit()
        return {"state":"Cancelled"}

def tick():
    # No identity switching. Scheduler must execute as authorized Administrator.
    if not guard.allowed("connect.files") or not guard.allowed("connect.automation"):return
    if frappe.conf.get("abenext_connect_sharefile_scheduled_export_verified") is not True or frappe.session.user!="Administrator":return
    rows=frappe.get_all(sync.PLAN,filters={"auto_state":"Requested","auto_due":["<=",str(int(time.time()))]},
        fields=["name"],order_by="auto_due asc,name asc",limit_page_length=3)
    for item in rows:
        try:
            with probe._lock():
                row=c._get(sync.PLAN,item.name)
                if row.auto_state!="Requested" or int(row.auto_due)>int(time.time()):continue
                _gate(row)
                if frappe.db.get_value(store.DOCTYPE,row.operation_key,"state")!="Pending":raise ValueError("Journal not pending")
                frappe.db.set_value(sync.PLAN,row.name,"auto_state","Running");frappe.db.commit()
            def authorize():
                current=c._get(sync.PLAN,item.name)
                if current.auto_state!="Running":raise ValueError("Schedule fence changed")
                _gate(current)
            result=sync._dispatch_test_upload(item.name,extra_authorize=authorize)
            with probe._lock():
                frappe.db.set_value(sync.PLAN,item.name,"auto_state","Complete" if result["verified"] else "Interrupted - review")
                frappe.db.commit()
        except Exception:
            frappe.db.rollback()
            # Never requeue a claimed plan, even if no provider write occurred.
            with probe._lock():
                row=c._get(sync.PLAN,item.name)
                if row.auto_state=="Running":
                    frappe.db.set_value(sync.PLAN,row.name,"auto_state","Interrupted - review")
                    frappe.db.commit()

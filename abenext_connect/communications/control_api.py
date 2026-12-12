"""Scoped communication timeline and deny-only central licensing readiness."""
import frappe
from abenext_connect.finance import desktop_probe as probe
from abenext_connect import entitlements
from abenext_connect.licensing_v2 import guard, service
from . import api

SOURCES=(
 ("WhatsApp text","Abenext Connect Inbound Message","status","received_at"),
 ("WhatsApp media","Abenext Connect Media Receipt","status","received_at"),
 ("Email","Abenext Connect Email Import","status","imported_at"),
 ("Attachment","Abenext Connect Communication Attachment","status","submitted_at"),
 ("Reply draft","Abenext Connect Reply Draft","status","prepared_at"),
 ("Portal delivery","Abenext Connect Delivery Plan","status","prepared_at"),
 ("Call handoff","Abenext Connect Call Handoff","status","prepared_at"),
 ("Synthetic sample","Abenext Connect Inbox Sample","status","recorded_at"),
)


@frappe.whitelist(methods=["GET"])
def history(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    filters={"customer":owner.name,"company_scope":company.name,"configuration":cfg.name,
             "configuration_revision":str(cfg.modified)}
    entries=[]
    for kind,table,status,when in SOURCES:
        for row in frappe.get_all(table,filters=filters,fields=["name",status,when],order_by=when+" desc,name desc",limit_page_length=50):
            entries.append({"kind":kind,"reference":row.name,"status":row.get(status),"at":str(row.get(when) or "")})
    entries.sort(key=lambda row:(row["at"],row["reference"]),reverse=True)
    return {"items":entries[:100],"scope":"Current company revision; latest 100 records; no call recordings"}


@frappe.whitelist(methods=["GET"])
def licensing(company_scope):
    probe._admin()
    owner,company,cfg=api._scope(company_scope)
    state=service.public_status()
    return {"contract":"Central Licensing API v2","licence":state,
            "server_customer_bound":bool(owner.get("server_customer_id")),
            "features":[{"feature":feature,"granted":guard.scoped_available(feature,owner.name,company.name)}
                        for feature in sorted(entitlements.FEATURE_IDS)],
            "activation_enabled":True,"metering_enabled":guard.scoped_available("connect.whatsapp.send",owner.name,company.name),
            "reason":"Signed licence and operation grants required. Production runtime verification remains a separate release gate."}

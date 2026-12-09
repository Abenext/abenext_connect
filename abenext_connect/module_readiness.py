"""Read-only, company-scoped development evidence for C01–C11."""
from .catalog import MODULES

# Every query uses a fixed Doctype and field names. Configuration-only legacy
# records are tied to the permanently bound company configuration.
# No secret fields, raw documents, message bodies, or provider requests.
SPECS = {
    "C01": (("Online connection","Abenext Connect Online Connection","current",{"authorized":1}),
            ("Master proposals","Abenext Connect Master Request","current",{})),
    "C02": (("Document drafts","Abenext Connect Document Draft","legacy",{}),
            ("Approved reviews","Abenext Connect Accounting Review","legacy",{"status":"Approved for review"})),
    "C03": (("OCR suggestions ready","Abenext Connect Document Draft","legacy",{"ocr_status":"Suggestions ready"}),
            ("Screening rejected","Abenext Connect Document Draft","legacy",{"ocr_status":"Screening rejected"})),
    "C04": (("Mapped ShareFile settings","Abenext Connect ShareFile Configuration","legacy",{"authorized":1,"folder_id":["is","set"]}),),
    "C05": (("WhatsApp channels","Abenext Connect Channel","current",{"provider":["!=","Frappe Email"]}),
            ("Reply drafts","Abenext Connect Reply Draft","current",{})),
    "C06": (("Email channels","Abenext Connect Channel","current",{"provider":"Frappe Email"}),
            ("Imported emails","Abenext Connect Email Import","current",{})),
    "C07": (("Inbound messages","Abenext Connect Inbound Message","current",{}),
            ("Local inbox samples","Abenext Connect Inbox Sample","current",{})),
    "C08": (("Call handoffs","Abenext Connect Call Handoff","current",{}),
            ("Linked call records","Abenext Connect Call Handoff","current",{"status":"Linked call"})),
    "C09": (("Enabled memberships","Abenext Connect Portal Membership","member",{"enabled":1}),
            ("Enabled grants","Abenext Connect Portal Document","grant",{"enabled":1}),
            ("Intake records","Abenext Connect Portal Intake","current",{}),
            ("Open requests","Abenext Connect Portal Request","current",{"status":"Open"})),
    "C10": (("Requested read schedules","Abenext Connect Sync Schedule","current",{"requested":1}),
            ("Historical job runs","Abenext Connect Sync Run","bound",{})),
    "C11": (("Assigned company","Abenext Connect Company Scope","company",{"enabled":1}),
            ("Enabled memberships","Abenext Connect Portal Membership","member",{"enabled":1})),
}

NEXT = {
    "C01":"Verify Desktop/Online company and reconciled transaction posting with test accounts.",
    "C02":"Verify private storage, approval and cross-company original denial.",
    "C03":"Verify isolated malware screening, OCR worker and accounting review.",
    "C04":"Verify selected authorized folder, import/export and version conflicts.",
    "C05":"Verify signed inbound webhook, consent and actual delivery evidence.",
    "C06":"Verify dedicated mailbox mapping, import and approved outbound workflow.",
    "C07":"Verify inbox scope, screened attachments, opt-out and human handover.",
    "C08":"Verify Engage contract, recipient consent and linked call evidence.",
    "C09":"Verify member access, upload screening, requests, reports and revocation.",
    "C10":"Verify scheduler fencing, idempotence, recovery and entitlement.",
    "C11":"Verify role permissions, onboarding, migration and restore.",
}


def scopes(customer,company,configuration,revision):
    member={"customer":customer,"company_scope":company}
    bound={**member,"configuration":configuration}
    return {"member":member,"bound":bound,
        "current":{**bound,"configuration_revision":revision},
        "legacy":{"configuration":configuration,"configuration_revision":revision},
        "grant":{**member,"configuration_revision":revision},
        "company":{"name":company,"customer":customer,"configuration":configuration}}


def rows_for(scope_map,features,count):
    rows=[]
    for code,key,title in MODULES:
        items=[]
        for label,doctype,scope,extra in SPECS[code]:
            value=count(doctype,{**scope_map[scope],**extra})
            items.append({"label":label,"count":value})
        rows.append({"code":code,"title":title,"schema_ready":all(x["count"] is not None for x in items),
            "evidence":items,"entitled":features.get("connect."+key) is True,
            "runtime_verified":False,"next_check":NEXT[code]})
    return rows


def collect(owner,company,cfg,features):
    import frappe
    if company.customer!=owner.name or company.configuration!=cfg.name:
        frappe.throw("Company scope differs.",frappe.PermissionError)
    scope=scopes(owner.name,company.name,cfg.name,str(cfg.modified))
    def count(doctype,filters):
        if not frappe.db.exists("DocType",doctype):
            return None
        # Do not silently substitute zero for unavailable migration metadata.
        meta=frappe.get_meta(doctype)
        if any(field!="name" and not meta.has_field(field) for field in filters):
            return None
        return frappe.db.count(doctype,filters)
    return rows_for(scope,features,count)

"""Administrator-only local mapping assistant and central AI readiness.

The published AI v1 contract has no Connect extraction/mapping task or
tenant-scoped Connect authorization. Never send documents to that API
or directly to an AI vendor. Local mapping is usable independently.
"""
import frappe
import json
from . import draft_api as drafts, mapping_policy as mapping
from . import approval_api as approvals
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.finance import online_snapshot_access
from abenext_connect import customer_api as customers
from abenext_connect import entitlements
from abenext_connect.customer_scope import key


@frappe.whitelist(methods=["GET"])
def readiness(configuration):
    probe._admin()
    cfg=frappe.get_doc(probe.DOCTYPE,configuration)
    company=customers._active(customers._get(customers.COMPANY,key("company",cfg.name)))
    owner=customers._active(customers._get(customers.CUSTOMER,company.customer))
    if company.configuration!=cfg.name:
        frappe.throw("Customer scope differs.",frappe.PermissionError)
    return {"customer":owner.customer_name,"company":company.company_name,
            "provider_mode":"Central Abenext Server only","local_mapping":True,
            "central_entitlement":entitlements.UnconfiguredEntitlements().allows("connect.intelligence"),
            "external_ai_enabled":False,
            "blockers":["Published AI v1 tasks do not cover Connect document extraction or mapping.",
                        "Approved tenant-scoped Connect authorization, task schema and metering contract required.",
                        "Customer consent, retention and provider runtime verification required."]}


@frappe.whitelist(methods=["GET"])
def suggest_mapping(name,snapshot):
    doc=drafts._doc(name)
    if not approvals._current(doc.configuration,doc.configuration_revision):
        frappe.throw("Company configuration changed.",frappe.ValidationError)
    cfg=frappe.get_doc(probe.DOCTYPE,doc.configuration)
    if cfg.provider=="Online":
        _,records=drafts._validate(online_snapshot_access.load,doc,snapshot)
    elif cfg.provider=="Desktop":
        records=drafts._validate(approvals._snapshot,doc,snapshot)
        if records is None:
            frappe.throw("Choose a current saved master snapshot.",frappe.ValidationError)
    else:
        frappe.throw("Unsupported provider.",frappe.ValidationError)
    result=drafts._validate(mapping.suggest,json.loads(doc.review_payload),records,cfg.provider)
    return {"revision":int(doc.review_revision),"source_digest":doc.content_digest,**result}

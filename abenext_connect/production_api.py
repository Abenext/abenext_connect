"""Readiness evidence only. Never declares a live installation ready."""
import frappe
from . import customer_api as customers
from .finance import desktop_probe as probe
from .entitlements import UnconfiguredEntitlements


@frappe.whitelist(methods=["GET"])
def readiness(company_scope):
    probe._admin()
    company=customers._get(customers.COMPANY,company_scope)
    owner=customers._get(customers.CUSTOMER,company.customer)
    cfg=frappe.get_doc(probe.DOCTYPE,company.configuration)
    revision=str(cfg.modified)
    current={"configuration":cfg.name}
    snapshots=frappe.db.count("Abenext Connect QB Snapshot",{
        **current,"configuration_modified":revision})
    if cfg.provider=="Online":
        snapshots=frappe.db.count("Abenext Connect Online Snapshot",{**current,"configuration_revision":revision,"customer":owner.name,"company_scope":company.name})
    drafts=frappe.db.count("Abenext Connect Document Draft",{
        **current,"configuration_revision":revision})
    approved=frappe.db.count("Abenext Connect Accounting Review",{
        **current,"configuration_revision":revision,"status":"Approved for review"})
    sf=frappe.db.get_value("Abenext Connect ShareFile Configuration",current,
        ["authorized","configuration_revision","folder_id"],as_dict=True)
    mapped=bool(sf and sf.authorized and sf.configuration_revision==revision and sf.folder_id)
    members=frappe.db.count(customers.MEMBER,{"company_scope":company.name,"enabled":1})
    grants=frappe.db.count(customers.GRANT,{"company_scope":company.name,"enabled":1})
    entitled=UnconfiguredEntitlements().allows("connect.finance")
    return {"customer":owner.customer_name,"company":company.company_name,
        "provider":cfg.provider,"production_ready":False,
        "evidence":{"master_snapshots":snapshots,"document_drafts":drafts,
                    "approved_reviews":approved,"sharefile_mapping_saved":mapped,
                    "enabled_memberships":members,"enabled_document_grants":grants,
                    "central_finance_entitlement":entitled},
        "milestones":[
          {"phase":"C2.5","label":"QuickBooks two-way sync","status":"Blocked","detail":"Desktop diagnostics and Online OAuth/master capture code exist; provider verification and two-way dispatch remain."},
          {"phase":"C2.6","label":"Production control center","status":"Started","detail":"Customer/company setup and readiness evidence; provider setup still restricted to Administrator."},
          {"phase":"C3","label":"Accounting","status":"Partial","detail":"Frozen review, duplicate checks and blocked export previews; actual posting and live register matching remain."},
          {"phase":"C4","label":"Documents / OCR","status":"Partial","detail":"Private diagnostic copies and limited OCR preview; permanent storage, complete extraction and worker verification remain."},
          {"phase":"C5","label":"ShareFile","status":"Partial","detail":"OAuth, direct-file import, upload preparation and read-job scheduler code; actual file transfer scheduling and provider verification remain."},
          {"phase":"C6","label":"Client portal","status":"Started","detail":"Explicit company membership and per-document grant; central entitlement blocks customer access."},
          {"phase":"C7","label":"Multi-customer onboarding","status":"Started","detail":"Explicit ownership records; signup, tenant-wide endpoint isolation and onboarding tests remain."},
          {"phase":"C8","label":"Central licensing","status":"Blocked","detail":"Published v1 contract is AI-specific; approved tenant-scoped Connect contract required."}
        ]}

"""Readiness evidence only. Never declares a live installation ready."""
import frappe
from . import customer_api as customers
from .finance import desktop_probe as probe
from .entitlements import FEATURE_IDS
from .licensing_v2.guard import scoped_available
from .licensing_v2.service import public_status
from .files import storage_api as storage
from . import module_readiness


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
    entitled=scoped_available("connect.finance",owner.name,company.name)
    scoped={**current,"customer":owner.name,"company_scope":company.name}
    master_requests=frappe.db.count("Abenext Connect Master Request",scoped)
    mappings=frappe.db.count("Abenext Connect Master Mapping",scoped)
    uploads=frappe.db.count("Abenext Connect ShareFile Upload Plan",scoped)
    jobs=frappe.db.count("Abenext Connect Sync Run",scoped)
    storage_status=storage._status(owner.name)
    features={k:scoped_available(k,owner.name,company.name) for k in sorted(FEATURE_IDS)}
    infrastructure={"private_storage_verified":storage_status["operator_verified"],"ocr_worker_enabled":frappe.conf.get("abenext_connect_ocr_worker_enabled") is True,"scanner_verified_flag":frappe.conf.get("abenext_connect_full_ocr_verified") is True,"read_scheduler_verified":frappe.conf.get("abenext_connect_read_scheduler_verified") is True,"desktop_registration_verified":frappe.conf.get("abenext_connect_desktop_registration_verified") is True}
    module_rows=module_readiness.collect(owner,company,cfg,features)
    return {"customer":owner.customer_name,"company":company.company_name,
        "module_readiness":module_rows,
        "provider":cfg.provider,"production_ready":False,"licence":public_status(),
        "evidence":{"master_snapshots":snapshots,"document_drafts":drafts,
                    "approved_reviews":approved,"sharefile_mapping_saved":mapped,
                    "enabled_memberships":members,"enabled_document_grants":grants,
                    "central_finance_entitlement":entitled,"master_requests":master_requests,"master_mappings":mappings,"sharefile_upload_plans":uploads,"sync_runs":jobs},
        "features":features,"infrastructure_flags":infrastructure,"storage":storage_status,
        "milestones":[
          {"phase":"C2.5","label":"QuickBooks two-way sync","status":"Blocked","detail":"Desktop diagnostics and Online OAuth/master capture code exist; provider verification and two-way dispatch remain."},
          {"phase":"C2.6","label":"Production control center","status":"Started","detail":"Customer/company setup, scoped evidence, operation and infrastructure readiness; live monitoring remains."},
          {"phase":"C3","label":"Accounting","status":"Partial","detail":"Frozen review, duplicate checks and blocked export previews; actual posting and live register matching remain."},
          {"phase":"C4","label":"Documents / OCR","status":"Partial","detail":"Private storage, bounded full OCR and scanner code; actual sandbox verification, secure customer intake and AI contract remain."},
          {"phase":"C5","label":"ShareFile","status":"Partial","detail":"OAuth, direct-file import, upload preparation and read-job scheduler code; actual file transfer scheduling and provider verification remain."},
          {"phase":"C6","label":"Client portal","status":"Partial","detail":"Member folders, preview, multi-file intake, requests, activity, branding and reporting code exist; scoped entitlement, migration and live screening tests remain."},
          {"phase":"C7","label":"Multi-customer onboarding","status":"Partial","detail":"Explicit ownership, existing-user assignment, onboarding checklist and welcome draft; live tenant isolation and account lifecycle tests remain."},
          {"phase":"C8","label":"Central licensing","status":"Staging","detail":"V2 contract integrated in review branch; registry approved, full provider and runtime verification required."}
        ]}

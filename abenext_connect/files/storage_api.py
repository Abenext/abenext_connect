"""Private storage adapter shared by manual upload, ShareFile and OCR.

Existing inline originals remain readable. New file storage requires explicit
customer ownership, operator backup verification, and customer quota policy.
No public file API, deletion, migration or entitlement activation.
"""
import base64
import frappe
from frappe.utils import now_datetime
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.customer_scope import key
from abenext_connect.intelligence import draft_policy as policy
from . import private_storage as storage

CUSTOMER="Abenext Connect Customer"
COMPANY="Abenext Connect Company Scope"
DOCTYPE="Abenext Connect Storage Policy"
DRAFT="Abenext Connect Document Draft"


def _operator_ready():
    # Administrator UI cannot set infrastructure readiness or backup assertion.
    return frappe.conf.get("abenext_connect_private_storage_verified") is True


def _owner(customer):
    if not probe._valid(customer,64):
        frappe.throw("Invalid customer.",frappe.ValidationError)
    doc=frappe.get_doc(CUSTOMER,customer)
    if not doc.enabled:
        frappe.throw("Customer disabled.",frappe.PermissionError)
    return doc


def _policy(customer):
    return frappe.db.get_value(DOCTYPE,key("storage-policy",customer),
        ["enabled","max_documents","max_mib"],as_dict=True)


def _usage(customer):
    # Count all originals in bound configurations, including legacy inline
    # copies and historical revisions. No cross-customer deduplication.
    result=frappe.db.sql("""SELECT COUNT(d.name) AS documents, COALESCE(SUM(d.byte_count),0) AS bytes
        FROM `tabAbenext Connect Document Draft` d
        JOIN `tabAbenext Connect Company Scope` c ON c.configuration=d.configuration
        WHERE c.customer=%s""",(customer,),as_dict=True)[0]
    return int(result.documents),int(result.bytes)


def _status(customer):
    current=_policy(customer)
    count,used=_usage(customer)
    return {"customer":customer,"enabled":bool(current and current.enabled),
            "max_documents":int(current.max_documents) if current else 100,
            "max_mib":int(current.max_mib) if current else 512,
            "documents":count,"bytes":used,"operator_verified":_operator_ready(),
            "commercial_activation":False}


@frappe.whitelist(methods=["GET"])
def status(customer):
    probe._admin()
    _owner(customer)
    return _status(customer)


@frappe.whitelist(methods=["POST"])
def configure(customer,max_documents,max_mib,enabled,confirmation):
    probe._admin()
    if confirmation!="CONFIRM_CUSTOMER_STORAGE_POLICY" or type(enabled) is not bool:
        frappe.throw("Confirm storage settings.",frappe.ValidationError)
    try:
        storage.validate_limits(max_documents,max_mib)
    except ValueError as exc:
        frappe.throw(str(exc),frappe.ValidationError)
    if enabled and not _operator_ready():
        frappe.throw("Operator must verify private storage permissions and backup/restore first.",frappe.ValidationError)
    with probe._lock():
        _owner(customer)
        count,used=_usage(customer)
        if enabled and (count>max_documents or used>max_mib*1024*1024):
            frappe.throw("Quota is below existing usage.",frappe.ValidationError)
        name=key("storage-policy",customer)
        values={"customer":customer,"enabled":int(enabled),"max_documents":max_documents,
                "max_mib":max_mib,"changed_by":frappe.session.user,"changed_at":now_datetime()}
        if frappe.db.exists(DOCTYPE,name):
            frappe.db.set_value(DOCTYPE,name,values)
        else:
            frappe.get_doc({"doctype":DOCTYPE,"name":name,**values}).insert(ignore_permissions=True,set_name=name)
        frappe.db.commit()
        return _status(customer)


def prepare_original(cfg,draft_name,raw,digest):
    """Caller holds existing site lock. Return fields for the new draft.

    An unbound or unconfigured company stays in the existing diagnostic
    storage path. Once a policy exists, disabled means stop new imports.
    """
    company=frappe.db.get_value(COMPANY,{"configuration":cfg.name},
        ["name","customer","enabled"],as_dict=True)
    if not company:
        return None
    _owner(company.customer)
    if not company.enabled:
        frappe.throw("Company disabled.",frappe.PermissionError)
    settings=_policy(company.customer)
    if not settings:
        return None
    if not settings.enabled or not _operator_ready():
        frappe.throw("Customer private storage intake is disabled or infrastructure is unverified.",frappe.PermissionError)
    count,used=_usage(company.customer)
    try:
        storage.check_quota(count,used,len(raw),int(settings.max_documents),int(settings.max_mib))
        storage.store(frappe.get_site_path("private"),company.customer,company.name,draft_name,raw,digest)
    except (ValueError,OSError):
        frappe.throw("Private original could not be saved. Check quota, permissions, disk space and backup configuration.",frappe.ValidationError)
    return {"storage_customer":company.customer,"storage_company":company.name,"original_base64":""}


def read_original(doc):
    """Internal reader. Public caller must authorize the document first."""
    customer=doc.get("storage_customer")
    company=doc.get("storage_company")
    if customer or company:
        bound=frappe.db.get_value(COMPANY,company,["customer","configuration"],as_dict=True)
        if not bound or bound.customer!=customer or bound.configuration!=doc.configuration:
            raise ValueError("Private original scope mismatch")
        try:
            raw=storage.read(frappe.get_site_path("private"),customer,company,doc.name,
                             int(doc.byte_count),doc.content_digest)
        except (OSError,ValueError,TypeError):
            raise ValueError("Private original unavailable or failed integrity check") from None
        result=policy.validate_original(doc.original_name,base64.b64encode(raw).decode("ascii"))
    else:
        result=policy.validate_original(doc.original_name,doc.original_base64)
    filename,mime,raw,digest=result
    if digest!=doc.content_digest or len(raw)!=doc.byte_count or mime!=doc.media_type:
        raise ValueError("Stored original failed integrity verification")
    return result

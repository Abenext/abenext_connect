"""Central grant binding for bounded ShareFile operations.

Call under the existing site/mapping lock and with no unrelated pending DB
writes. A provider operation starts only after the central grant and durable
Started fence. No provider replay is performed by this module.
"""
from contextlib import contextmanager
import secrets
import frappe
from abenext_connect import customer_api as customers
from abenext_connect.licensing_v2 import guard, usage, client

FEATURE="connect.files"


def scope(doc):
    from . import sharefile_api as api
    cfg=frappe.get_doc(api.probe.DOCTYPE,doc.configuration)
    company=customers._active(customers._get(customers.COMPANY,customers.rules.key("company",cfg.name)))
    owner=customers._active(customers._get(customers.CUSTOMER,company.customer))
    if (company.configuration!=cfg.name or doc.name!=api._key(cfg.name)
            or doc.configuration_revision!=str(cfg.modified)):
        raise client.ClientError("Current ShareFile company mapping required")
    guard.require_scope(FEATURE,owner.name,company.name)
    return owner,company


@contextmanager
def operation(doc,purpose,details,*,operation_id=None,scheduled=False):
    owner,company=scope(doc)
    if scheduled:guard.require_scope("connect.automation",owner.name,company.name)
    # Fresh explicit browser reads have independent identities. Scheduled
    # work, OAuth callbacks and uploads supply persisted stable operation IDs.
    operation_id=operation_id or secrets.token_hex(32)
    payload={"purpose":purpose,"configuration":doc.configuration,
        "revision":doc.configuration_revision,"account":doc.subdomain,
        "control_plane":doc.control_plane or "","folder":doc.folder_id or "",
        "details":details}
    args=dict(customer=owner.name,company_scope=company.name,feature=FEATURE,
              action="sync",operation_id=operation_id,payload=payload)
    name=usage.reserve(**args)
    usage.begin(name,**args)
    try:
        yield lambda: usage.verify_started(name,**args)
    except Exception:
        frappe.db.rollback()
        usage.finish(name,"unknown",0)
        raise
    else:
        usage.finish(name,"used",0)

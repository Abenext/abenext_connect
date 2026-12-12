"""Internal automatic import batch, with no user impersonation.

Bounded network and scanning now run under the existing site lock to keep
mapping and grant scope stable. Current scheduler fence,
folder, storage and scoped authorization are rechecked before persistence.
No remote mutation, recursive traversal or overwrite.
"""
import base64
import frappe
from frappe.utils import now_datetime
from abenext_connect import entitlements
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import draft_api as drafts, draft_policy
from abenext_connect.intelligence.approval_policy import fingerprint
from abenext_connect.intelligence.full_extract import scan_original
from abenext_connect.intelligence.ocr_sandbox import sandbox_runner
from . import sharefile_api as api, sharefile_protocol as sf, sharefile_transfer as transfer
from . import sharefile_import_api as imports, sharefile_sync_api as sync, storage_api as storage
from . import scheduled_import_policy as policy
from . import sharefile_licensing as licensing
from abenext_connect.customer_scope import key


def _allowed(owner,company,cfg,conn,schedule):
    saved=frappe.db.get_value(sync.POLICY,key("sharefile-sync",company.name),
        ["customer","company_scope","configuration","scope_key","direction","frequency","requested"],as_dict=True)
    if not saved or not saved.requested or saved.direction not in ("Import only","Two-way"):
        return False
    if (saved.customer!=owner.name or saved.company_scope!=company.name or saved.configuration!=cfg.name
        or saved.scope_key!=imports._scope(conn) or saved.frequency!=schedule.frequency):
        raise ValueError("ShareFile import policy changed")
    for feature in ("connect.files","connect.documents","connect.automation"):
        entitlements.require_scoped(feature,owner.name,company.name)
    settings=storage._policy(owner.name)
    if not (settings and settings.enabled and storage._operator_ready()
        and frappe.conf.get("abenext_connect_sharefile_download_enabled") is True
        and frappe.conf.get("abenext_connect_sharefile_auto_import_verified") is True
        and frappe.conf.get("abenext_connect_full_ocr_verified") is True
        and frappe.conf.get("abenext_connect_ocr_worker_enabled") is True):
        raise ValueError("Private storage, scanner and automatic download infrastructure not verified")
    return True


def _read(origin,folder,identity,bearer):
    path=origin+"/sf/v3/Items("+sf.item_id(identity)+")"
    metadata=transfer.file_metadata(sf.request_json("GET",path,bearer=bearer),identity)
    transfer.parent_matches(sf.request_json("GET",path+"/Parent",bearer=bearer),folder)
    raw=transfer.download(origin,identity,bearer,frappe.conf.get("abenext_connect_sharefile_storage_hosts"),metadata["size"])
    if transfer.file_metadata(sf.request_json("GET",path,bearer=bearer),identity)!=metadata:
        raise ValueError("Remote file changed during download")
    transfer.parent_matches(sf.request_json("GET",path+"/Parent",bearer=bearer),folder)
    filename,mime,raw,digest=draft_policy.validate_original(metadata["filename"],base64.b64encode(raw).decode("ascii"))
    scan_original(raw,runner=sandbox_runner)
    return metadata,filename,mime,raw,digest


def run_batch(run_name,lease):
    from abenext_connect.sync import scheduler
    with probe._lock():
        job,schedule,(owner,company,cfg,conn)=scheduler._active(run_name,lease)
        folder=sf.item_id(conn.folder_id)
        scope=imports._scope(conn)
        origin=sf.origin(conn.subdomain,conn.control_plane)
        download=_allowed(owner,company,cfg,conn,schedule)
        with licensing.operation(conn,"scheduled-listing",{"run":run_name,"scope":scope},
                operation_id=key("sharefile-scheduled-list-v2",run_name),scheduled=True):
            bearer=api._access(conn)
            listing=sf.children(sf.request_json("GET",origin+"/sf/v3/Items("+folder+")/Children?$top=100",bearer=bearer))
    result={"listed_items":len(listing["items"]),"partial":bool(listing["more"]),"provider_writes":0,"downloaded":0}
    if not download:return result
    known={r["id"] for r in listing["items"] if frappe.db.exists(imports.DOCTYPE,fingerprint(scope,r["id"]))}
    for identity in policy.select(listing,known):
        with probe._lock():
            job,schedule,(owner,company,cfg,conn)=scheduler._active(run_name,lease)
            if not _allowed(owner,company,cfg,conn,schedule) or imports._scope(conn)!=scope:
                raise ValueError("Import authorization changed")
            with licensing.operation(conn,"scheduled-download",{"run":run_name,"scope":scope,"file":identity},
                    operation_id=key("sharefile-scheduled-file-v2",run_name,identity),scheduled=True):
                bearer=api._access(conn)
                metadata,filename,mime,raw,digest=_read(origin,folder,identity,bearer)
        with probe._lock():
            job,schedule,(owner,company,cfg,conn)=scheduler._active(run_name,lease)
            if not _allowed(owner,company,cfg,conn,schedule) or imports._scope(conn)!=scope:
                raise ValueError("Import authorization changed")
            name=fingerprint(scope,identity)
            if frappe.db.exists(imports.DOCTYPE,name):continue
            previous=frappe.get_all(imports.DOCTYPE,filters={"scope_key":scope,"stream_id":metadata["stream"]},
                fields=["remote_id","content_digest"],order_by="creation desc",limit_page_length=1)
            status=transfer.relation({"id":previous[0].remote_id,"digest":previous[0].content_digest} if previous else None,digest,identity)
            if status=="Version identity conflict":raise ValueError("Version identity conflict")
            doc=drafts.persist_original(cfg,filename,mime,raw,digest)
            if doc.storage_customer!=owner.name or doc.storage_company!=company.name:
                raise ValueError("Verified private storage required")
            frappe.get_doc({"doctype":imports.DOCTYPE,"name":name,"configuration":cfg.name,
                "configuration_revision":str(cfg.modified),"scope_key":scope,"subdomain":conn.subdomain,
                "folder_id":folder,"remote_id":identity,"stream_id":metadata["stream"],"filename":filename,
                "content_digest":digest,"byte_count":len(raw),"draft":doc.name,"imported_at":now_datetime(),
                "imported_by":schedule.changed_by,"import_status":status}).insert(ignore_permissions=True,set_name=name)
            # Attribute the authorized schedule owner without impersonating them.
            frappe.db.commit()
            result["downloaded"]+=1
    return result

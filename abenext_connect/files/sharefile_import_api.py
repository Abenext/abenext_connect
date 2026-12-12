"""Administrator diagnostic: import a current file within the verified folder tree.

No remote writes, deletion, overwrite or automatic recursive import.
New originals may enter the existing screened local OCR queue.
"""
import base64
import frappe
from frappe.utils import now_datetime
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import draft_api as drafts
from abenext_connect.intelligence import draft_policy as policy
from abenext_connect.intelligence.approval_policy import fingerprint
from . import sharefile_api as api
from . import sharefile_protocol as sf
from . import sharefile_transfer as transfer
from . import sharefile_licensing as licensing
from abenext_connect.licensing_v2 import guard

DOCTYPE="Abenext Connect ShareFile Import"


def _scope(doc):
    return fingerprint(doc.configuration,doc.configuration_revision,doc.subdomain,doc.control_plane,doc.folder_id)


def _view(row):
    return {"name":row.name,"draft":row.draft,"filename":row.filename,
            "remote_id":row.remote_id,"stream_id":row.stream_id,"digest":row.content_digest,
            "size":row.byte_count,"status":row.import_status,"imported_at":str(row.imported_at)}


@frappe.whitelist(methods=["POST"])
def import_file(configuration,remote_id,confirmation,folder_path=None,manual_scope=None):
    probe._admin()
    if confirmation!="AUTHORIZED_SHAREFILE_IMPORT":
        frappe.throw("Confirm trusted authorized document import.",frappe.ValidationError)
    # Operator approves exact storage host(s) and public-only egress before test.
    if frappe.conf.get("abenext_connect_sharefile_download_enabled") is not True:
        frappe.throw("ShareFile download diagnostic is not enabled by the server operator.",frappe.ValidationError)
    with probe._lock():
        if manual_scope is not None:
            from . import sharefile_sync_api
            cfg,_,doc=sharefile_sync_api.require_manual_scope(configuration,manual_scope)
            if folder_path not in (None,[]):
                frappe.throw("Sync preview supports the mapped root only.",frappe.ValidationError)
        else:
            cfg=api._cfg(configuration)
            doc=api._doc(configuration)
        try:
            identity=sf.item_id(remote_id)
            owner,company=licensing.scope(doc)
            guard.require_scope("connect.documents",owner.name,company.name)
            with licensing.operation(doc,"file-import",{"file":identity,"path":folder_path}):
                bearer=api._access(doc)
                origin=sf.origin(doc.subdomain,doc.control_plane)
                folder,trail=api._browse_scope(doc,folder_path,bearer,origin)
                path=origin+"/sf/v3/Items("+identity+")"
                metadata=transfer.file_metadata(sf.request_json("GET",path,bearer=bearer),identity)
                transfer.parent_matches(sf.request_json("GET",path+"/Parent",bearer=bearer),folder)
                # Require version to be currently present in bounded direct-child
                # listing, not a historic version, symbolic link or other folder.
                listing=sf.children(sf.request_json("GET",origin+"/sf/v3/Items("+folder+")/Children?$top=100",bearer=bearer))
                if not any(row["id"]==identity for row in listing["items"]):
                    raise ValueError("Choose a current file from the mapped folder preview")
                scope=_scope(doc)
                raw=transfer.download(origin,identity,bearer,
                    frappe.conf.get("abenext_connect_sharefile_storage_hosts"),metadata["size"])
                # Recheck current metadata and parent before any local persistence.
                if transfer.file_metadata(sf.request_json("GET",path,bearer=bearer),identity)!=metadata:
                    raise ValueError("Remote file changed during download")
                transfer.parent_matches(sf.request_json("GET",path+"/Parent",bearer=bearer),folder)
                if api._browse_scope(doc,folder_path,bearer,origin)!=(folder,trail):
                    raise ValueError("Folder changed during import")
                filename,mime,raw,digest=policy.validate_original(metadata["filename"],base64.b64encode(raw).decode("ascii"))
        except (ValueError,TypeError) as exc:
            frappe.throw(str(exc),frappe.ValidationError)
        # Revalidate connection/folder scope after network operations.
        guard.require_scope("connect.documents",owner.name,company.name)
        licensing.scope(doc)
        current=api._doc(configuration)
        if not current.authorized or _scope(current)!=scope or str(cfg.modified)!=current.configuration_revision:
            frappe.throw("ShareFile mapping changed.",frappe.ValidationError)
        key=fingerprint(scope,identity)
        if frappe.db.exists(DOCTYPE,key):
            previous=frappe.get_doc(DOCTYPE,key)
            if previous.content_digest!=digest or previous.configuration!=cfg.name or previous.scope_key!=scope:
                frappe.throw("Version identity conflict; prior local copy retained.",frappe.ValidationError)
            stored=drafts.persist_original(cfg,filename,mime,raw,digest)
            if previous.draft!=stored.name:
                frappe.throw("Version history does not match original.",frappe.ValidationError)
            frappe.db.commit()
            return {**_view(previous),"created":False,"ocr_status":stored.ocr_status or "Not run"}
        previous=frappe.get_all(DOCTYPE,filters={"scope_key":scope,"stream_id":metadata["stream"]},
            fields=["remote_id","content_digest"],order_by="creation desc",limit_page_length=1)
        status=transfer.relation({"id":previous[0].remote_id,"digest":previous[0].content_digest} if previous else None,digest,identity)
        if status=="Version identity conflict":
            frappe.throw("Version identity conflict.",frappe.ValidationError)
        draft_key=policy.draft_key(cfg.name,str(cfg.modified),digest)
        created=not frappe.db.exists(drafts.DOCTYPE,draft_key)
        draft=drafts.persist_original(cfg,filename,mime,raw,digest)
        if created and frappe.conf.get("abenext_connect_ocr_worker_enabled") is True and frappe.conf.get("abenext_connect_full_ocr_verified") is True:
            frappe.db.set_value(drafts.DOCTYPE,draft.name,"ocr_status","Waiting for OCR",update_modified=False)
            draft.ocr_status="Waiting for OCR"
        row=frappe.get_doc({"doctype":DOCTYPE,"name":key,"configuration":cfg.name,
             "configuration_revision":current.configuration_revision,"scope_key":scope,
             "subdomain":current.subdomain,"folder_id":folder,"remote_id":identity,
             "stream_id":metadata["stream"],"filename":filename,"content_digest":digest,
             "byte_count":len(raw),"draft":draft.name,"imported_at":now_datetime(),
             "imported_by":frappe.session.user,"import_status":status})
        row.insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
        result={**_view(row),"created":created,"ocr_status":draft.ocr_status or "Not run"}
    if result["ocr_status"]=="Waiting for OCR":
        try:
            from abenext_connect.intelligence.ocr_jobs import tick
            tick()
        except Exception:
            pass
    return result


@frappe.whitelist(methods=["GET"])
def history(configuration):
    doc=api._doc(configuration)
    if not doc.authorized or not doc.folder_id or str(frappe.db.get_value(probe.DOCTYPE,doc.configuration,"modified"))!=doc.configuration_revision:
        return []
    rows=frappe.get_all(DOCTYPE,filters={"configuration":doc.configuration,"scope_key":_scope(doc)},
                        fields=["name","draft","filename","remote_id","stream_id","content_digest","byte_count","import_status","imported_at"],
                        order_by="creation desc",limit_page_length=100)
    result=[]
    for row in rows:
        original=frappe.db.get_value(drafts.DOCTYPE,row.draft,
            ["configuration","configuration_revision","content_digest","review_status","ocr_status","library_recycled_at"],as_dict=True)
        current=bool(original and original.configuration==doc.configuration and
            original.configuration_revision==doc.configuration_revision and
            original.content_digest==row.content_digest and not original.library_recycled_at)
        result.append({**_view(row),"available":current,
            "review_status":original.review_status if current else "Unavailable",
            "ocr_status":(original.ocr_status or "Not run") if current else "Unavailable"})
    return result

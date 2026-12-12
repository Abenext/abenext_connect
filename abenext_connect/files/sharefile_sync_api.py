"""Scoped ShareFile upload preparation, scheduling and gated test dispatch."""
import json
from abenext_connect.licensing_v2 import guard
from . import sharefile_licensing as licensing
from abenext_connect.sync import dispatch
from . import sharefile_write
import frappe
from frappe.utils import now_datetime
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.intelligence import draft_api as drafts
from abenext_connect.intelligence import approval_api as approvals
from abenext_connect.intelligence import approval_policy as rules
from abenext_connect import customer_api as customers
from . import sharefile_api as api
from . import sharefile_import_api as imports
from . import sharefile_protocol as sf
from . import sharefile_upload as upload
from . import sharefile_schedule_policy as schedule
from . import storage_api as storage
from abenext_connect.sync import store
from abenext_connect.sync.reconcile import Scope

PLAN="Abenext Connect ShareFile Upload Plan"
POLICY="Abenext Connect ShareFile Sync Policy"


def _context(configuration):
    probe._admin()
    cfg=api._cfg(configuration)
    company=customers._active(customers._get(customers.COMPANY,customers.rules.key("company",cfg.name)))
    customers._active(customers._get(customers.CUSTOMER,company.customer))
    doc=api._doc(cfg.name)
    if (company.configuration!=cfg.name or not doc.authorized or not doc.folder_id
            or doc.configuration_revision!=str(cfg.modified)):
        frappe.throw("Current customer/company mapping and authorized ShareFile folder required.",frappe.ValidationError)
    return cfg,company,doc


def _view(row):
    return {"operation_key":row.get("operation_key") or "", "journal_state":frappe.db.get_value(store.DOCTYPE,row.operation_key,"state") if row.get("operation_key") else "Legacy preview",
            "remote_id":row.get("remote_id") or "", "remote_revision":row.get("remote_revision") or "",
            "name":row.name,"draft":row.draft,"filename":row.filename,"size":row.byte_count,
            "state":row.state,"digest":row.content_digest,"prepared_at":str(row.prepared_at),
            "auto_state":row.get("auto_state") or "", "auto_due":row.get("auto_due") or "", "dispatch_enabled":False}


def _manual_scope(cfg,company,doc):
    return rules.fingerprint("sharefile-manual-sync-v1",company.customer,company.name,cfg.name,
                             str(cfg.modified),imports._scope(doc))


def require_manual_scope(configuration,expected):
    cfg,company,doc=_context(configuration)
    if not isinstance(expected,str) or expected!=_manual_scope(cfg,company,doc):
        frappe.throw("Sync scope changed. Preview again.",frappe.ValidationError)
    return cfg,company,doc


@frappe.whitelist(methods=["POST"])
def sync_preview(configuration,direction):
    """Read the current mapped root only; prepare no writes or jobs."""
    probe._admin()
    if direction not in schedule.DIRECTIONS:
        frappe.throw("Choose a valid sync direction",frappe.ValidationError)
    with probe._lock():
        cfg,company,doc=_context(configuration)
        try:
            with licensing.operation(doc,"sync-preview",{"direction":direction}):
                with licensing.operation(doc,"upload-preparation",{"draft":draft,"review_digest":digest,"content_digest":checksum}):
                bearer=api._access(doc)
                    origin=sf.origin(doc.subdomain,doc.control_plane)
                    folder=sf.item_id(doc.folder_id)
                    sf.folder(sf.request_json("GET",origin+"/sf/v3/Items("+folder+")",bearer=bearer),folder)
                    listing=sf.children(sf.request_json("GET",origin+"/sf/v3/Items("+folder+")/Children?$top=100",bearer=bearer))
            except (ValueError,TypeError) as exc:
                frappe.throw(str(exc),frappe.ValidationError)
            scope=imports._scope(doc)
            remote_ids=[row["id"] for row in listing["items"] if row["type"]=="File"]
            seen=frappe.get_all(imports.DOCTYPE,filters={"configuration":cfg.name,"scope_key":scope,
                "remote_id":["in",remote_ids]},fields=["remote_id"],limit_page_length=100) if remote_ids else []
            originals=approved_originals(cfg.name) if direction!="Import only" else []
            plans=upload_history(cfg.name) if direction!="Import only" else []
            result=schedule.preview_candidates(listing,[row.remote_id for row in seen],originals,plans,direction)
            current,owner,live=require_manual_scope(cfg.name,_manual_scope(cfg,company,doc))
            return {**result,"scope":_manual_scope(current,owner,live),"folder":doc.folder_name,
                    "direction":direction,"import_enabled":frappe.conf.get("abenext_connect_sharefile_download_enabled") is True,
                    "checked_at":str(now_datetime()),"remote_write":False}


    @frappe.whitelist(methods=["GET"])
    def approved_originals(configuration):
        cfg,company,doc=_context(configuration)
        return frappe.get_all(drafts.DOCTYPE,filters={"configuration":cfg.name,
            "configuration_revision":str(cfg.modified),"review_status":"Approved for review",
            "storage_customer":company.customer,"storage_company":company.name},
            fields=["name","original_name","byte_count"],order_by="modified desc",limit_page_length=100)


    @frappe.whitelist(methods=["POST"])
    def prepare_upload(configuration,draft,confirmation,manual_scope=None):
        probe._admin()
        if confirmation!="PREPARE_SHAREFILE_UPLOAD_ONLY":
            frappe.throw("Confirm preparation only. No remote write.",frappe.ValidationError)
        with probe._lock():
            cfg,company,doc=require_manual_scope(configuration,manual_scope) if manual_scope is not None else _context(configuration)
            original=drafts._doc(draft)
            if (original.configuration!=cfg.name or original.configuration_revision!=str(cfg.modified)
                    or original.review_status!="Approved for review"
                    or original.storage_customer!=company.customer or original.storage_company!=company.name):
                frappe.throw("Select an approved original in current customer private storage.",frappe.PermissionError)
            records=frappe.get_all(approvals.REVIEW,filters={"draft":original.name,
                "draft_revision":int(original.review_revision),"status":"Approved for review"},
                fields=["name"],limit_page_length=2)
            if len(records)!=1:
                frappe.throw("Unique independent review required.",frappe.ValidationError)
            review=approvals._read(records[0].name)
            validation=json.loads(review.validation_payload)
            digest=rules.freeze(json.loads(original.review_payload),cfg.name,int(original.review_revision),
                original.content_digest,review.snapshot or "",validation)
            if (review.review_digest!=digest or review.source_digest!=original.content_digest
                    or review.configuration!=cfg.name or review.configuration_revision!=str(cfg.modified)
                    or review.decided_by!=review.reviewer
                    or not approvals._assigned(cfg.name,str(cfg.modified),review.reviewer)
                    or review.decided_by!=review.reviewer
                    or not rules.independent(review.decided_by,review.submitted_by,review.reviewer)):
                frappe.throw("Frozen approval evidence differs.",frappe.ValidationError)
            scope=imports._scope(doc)
            try:
                filename,mime,raw,checksum=storage.read_original(original)
                folder=sf.item_id(doc.folder_id)
                bearer=api._access(doc)
                listing=sf.children(sf.request_json("GET",sf.origin(doc.subdomain,doc.control_plane)+
                    "/sf/v3/Items("+folder+")/Children?$top=100",bearer=bearer))
                upload.preflight(filename,listing)
                upload.request_path(folder,filename,len(raw))
        except (ValueError,OSError) as exc:
            frappe.throw(str(exc),frappe.ValidationError)
        key=rules.fingerprint("sharefile-upload-preview",company.customer,company.name,scope,original.name,digest,checksum)
        target=rules.fingerprint(filename.casefold())
        journal_scope=Scope(company.customer,"sharefile",scope,"File",target)
        operation=rules.fingerprint("sharefile-upload-v1",store.scope_key(journal_scope))
        old=frappe.db.get_value(PLAN,{"operation_key":operation},"name")
        if old and old!=key:
            frappe.throw("Another approved file targets this remote filename; review conflict.",frappe.ValidationError)
        journal=store.ensure(operation,journal_scope)
        if journal.state!="Pending":
            frappe.throw("Prior operation requires reconciliation.",frappe.ValidationError)
        if frappe.db.exists(PLAN,key):
            frappe.db.set_value(PLAN,key,"operation_key",operation)
            frappe.db.commit()
            return _view(frappe.get_doc(PLAN,key))
        row=frappe.get_doc({"doctype":PLAN,"name":key,"customer":company.customer,
            "company_scope":company.name,"configuration":cfg.name,"scope_key":scope,
            "draft":original.name,"review":review.name,"review_digest":digest,
            "content_digest":checksum,"filename":filename,"byte_count":len(raw),
            "operation_key":operation,"state":"Prepared - blocked","prepared_at":now_datetime(),"prepared_by":frappe.session.user})
        row.insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
        return _view(row)


@frappe.whitelist(methods=["GET"])
def upload_history(configuration):
    cfg,company,doc=_context(configuration)
    rows=frappe.get_all(PLAN,filters={"customer":company.customer,"company_scope":company.name,
        "configuration":cfg.name,"scope_key":imports._scope(doc)},
        fields=["name","draft","filename","byte_count","state","content_digest","prepared_at","operation_key","auto_state","auto_due","remote_id","remote_revision"],
        order_by="creation desc",limit_page_length=100)
    return [_view(row) for row in rows]


def _policy_view(company,doc):
    row=frappe.db.get_value(POLICY,customers.rules.key("sharefile-sync",company.name),
        ["scope_key","direction","frequency","requested"],as_dict=True)
    current=bool(row and row.scope_key==imports._scope(doc))
    return {"direction":row.direction if current else "Two-way",
            "frequency":row.frequency if current else "Manual",
            "requested":bool(current and row.requested),"effective_enabled":False,
            "status":"Mapping changed; save settings again" if row and not current else
                     "Requested; activation blocked" if current and row.requested else "Not scheduled",
            "blockers":["Verified central Connect entitlement and operation grants required.",
                        "Production dispatch and conflict reconciliation remain gated.",
                        "Provider runtime, storage and scheduler tests pending."]}


@frappe.whitelist(methods=["GET"])
def sync_settings(configuration):
    _,company,doc=_context(configuration)
    return _policy_view(company,doc)


@frappe.whitelist(methods=["POST"])
def save_sync_settings(configuration,direction,frequency,requested):
    probe._admin()
    try:
        values=schedule.normalize(direction,frequency,requested)
    except ValueError as exc:
        frappe.throw(str(exc),frappe.ValidationError)
    with probe._lock():
        cfg,company,doc=_context(configuration)
        name=customers.rules.key("sharefile-sync",company.name)
        data={"customer":company.customer,"company_scope":company.name,"configuration":cfg.name,
              "scope_key":imports._scope(doc),"direction":values["direction"],"frequency":values["frequency"],
              "requested":int(values["requested"]),"changed_at":now_datetime(),"changed_by":frappe.session.user}
        if frappe.db.exists(POLICY,name):
            frappe.db.set_value(POLICY,name,data)
        else:
            frappe.get_doc({"doctype":POLICY,"name":name,**data}).insert(ignore_permissions=True,set_name=name)
        frappe.db.commit()
        return _policy_view(company,doc)


@frappe.whitelist(methods=["POST"])
def dispatch_test_upload(plan,confirmation):
    """One authorized test-folder upload; no overwrite or scheduled write."""
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_TEST_FOLDER_UPLOAD":
        frappe.throw("Confirm one test-folder upload.",frappe.ValidationError)
    return _dispatch_test_upload(plan)


def _dispatch_test_upload(plan,extra_authorize=None):
    return _dispatch_upload(plan,production=False,extra_authorize=extra_authorize)


def _owner_reference(row,cfg,company,connection):
    if row.customer!=company.customer or row.company_scope!=company.name or row.scope_key!=imports._scope(connection):
        raise PermissionError("Current folder and tenant required")
    return rules.fingerprint("sharefile-production-owner-v1",row.name,row.review_digest,
        row.content_digest,company.customer,company.name,cfg.name,str(cfg.modified),
        imports._scope(connection),connection.folder_id)


def _owner_approved(row,cfg,company,connection):
    reference=_owner_reference(row,cfg,company,connection)
    allowed=frappe.conf.get("abenext_connect_sharefile_owner_approved_operations")
    if (frappe.conf.get("abenext_connect_sharefile_production_upload_verified") is not True
        or not isinstance(allowed,list) or reference not in allowed):
        raise PermissionError("Exact owner-approved live upload required")


@frappe.whitelist(methods=["POST"])
def production_approval_reference(plan):
    probe._admin()
    row=frappe.get_doc(PLAN,plan)
    cfg,company,connection=_context(row.configuration)
    return {"approval_reference":_owner_reference(row,cfg,company,connection),"authorized":False}


@frappe.whitelist(methods=["POST"])
def dispatch_production_upload(plan,confirmation):
    probe._admin()
    if confirmation!="AUTHORIZE_ONE_REAL_SHAREFILE_UPLOAD":
        raise ValueError("Confirm this exact real file upload")
    return _dispatch_upload(plan,production=True)


def _dispatch_upload(plan,*,production,extra_authorize=None):
    probe._admin()
    initial=frappe.get_doc(PLAN,plan)
    cfg,company,connection=_context(initial.configuration)
    guard.require_scope("connect.files",company.customer,company.name)
    if production:
        _owner_approved(initial,cfg,company,connection)
    else:
        guard.require_scope("connect.files",company.customer,company.name)
        if frappe.conf.get("abenext_connect_sharefile_test_upload_verified") is not True or imports._scope(connection) not in (frappe.conf.get("abenext_connect_sharefile_test_upload_scopes") or []):
            frappe.throw("Test upload infrastructure not verified.",frappe.PermissionError)
    if prepare_upload(cfg.name,initial.draft,"PREPARE_SHAREFILE_UPLOAD_ONLY")["name"]!=plan:
        frappe.throw("Plan identity changed.",frappe.ValidationError)
    with probe._lock():
        row=frappe.get_doc(PLAN,plan)
        cfg,company,connection=_context(row.configuration)
        scope=Scope(company.customer,"sharefile",imports._scope(connection),"File",rules.fingerprint(row.filename.casefold()))
        operation=rules.fingerprint("sharefile-upload-v1",store.scope_key(scope))
        if operation!=row.operation_key:raise ValueError("Operation differs")
        origin=sf.origin(connection.subdomain,connection.control_plane)
        folder=sf.item_id(connection.folder_id)
        hosts=frappe.conf.get("abenext_connect_sharefile_storage_hosts")
        def authorize():
            if extra_authorize:extra_authorize()
            current,co,live=_context(row.configuration)
            guard.require_scope("connect.files",co.customer,co.name)
            if production:
                _owner_approved(row,current,co,live)
            else:
                guard.require_scope("connect.files",co.customer,co.name)
                if (frappe.conf.get("abenext_connect_sharefile_test_upload_verified") is not True
                    or row.scope_key not in (frappe.conf.get("abenext_connect_sharefile_test_upload_scopes") or [])):
                    raise PermissionError("Test upload infrastructure not verified")
            original=drafts._doc(row.draft)
            review=approvals._read(row.review)
            validation=json.loads(review.validation_payload)
            if (co.name!=company.name or co.customer!=company.customer or imports._scope(live)!=row.scope_key
                or original.configuration!=current.name or original.configuration_revision!=str(current.modified)
                or original.storage_customer!=co.customer or original.storage_company!=co.name
                or original.review_status!="Approved for review" or review.status!=original.review_status
                or review.source_digest!=row.content_digest or original.content_digest!=row.content_digest
                or int(original.review_revision)!=review.draft_revision or review.review_digest!=row.review_digest
                or not approvals._assigned(current.name,str(current.modified),review.reviewer)
                or not rules.independent(review.decided_by,review.submitted_by,review.reviewer)
                or rules.freeze(json.loads(original.review_payload),current.name,int(original.review_revision),original.content_digest,review.snapshot or "",validation)!=row.review_digest):
                raise ValueError("Upload approval changed")
        def preflight():
            name,mime,raw,digest=storage.read_original(drafts._doc(row.draft))
            if name!=row.filename or digest!=row.content_digest or len(raw)!=row.byte_count:raise ValueError("Original changed")
            with licensing.operation(connection,"upload-preflight",{"operation":operation,"digest":digest}):
                bearer=api._access(connection)
                upload.preflight(name,sharefile_write.listing(origin,folder,bearer))
            return (name,mime,raw,digest)
        def send(evidence):
            # The business journal has already durably fenced dispatch.
            # The stable central ID prevents a second upload even if the
            # provider accepted bytes but the response or readback was lost.
            with licensing.operation(connection,"upload",{"plan":plan,"review":row.review_digest,
                    "digest":row.content_digest,"size":row.byte_count},operation_id=operation):
                authorize()
                bearer=api._access(connection)
                name,mime,raw,digest=evidence
                sharefile_write.create(origin,folder,bearer,hosts,*evidence)
                proof=sharefile_write.read_back(origin,folder,bearer,hosts,name,raw,digest)
                if proof["verified"] is not True:raise ValueError("Upload outcome unknown")
                return proof
        def verify(evidence,ack):
            frappe.db.set_value(PLAN,row.name,{"remote_id":ack["id"],"remote_revision":ack["stream"]})
            return ack["verified"]
        return dispatch.execute(journal=dispatch.FrappeJournal(),operation=operation,scope=scope,
            authorize=authorize,preflight=preflight,transmit=send,read_back=verify)

"""Central entitlement guard for Connect only.

The rollout is deliberately fail-closed for unmapped RPCs. Complete the
allowlist/adapter audit before merging the licensing branch. Frappe/ERPNext
business records outside Connect are not affected. Local ACLs remain required.
"""
from . import service,client
from .operation_policy import FEATURES

INTERNAL={"Abenext Connect Licence Installation","Abenext Connect Licence Operation"}
LICENCE_RPC={"abenext_connect.licensing_v2.api."+x for x in ("status","mode","activate","refresh","settlement_status")}
# Verified local reads only. GET alone is not a proof: OAuth callbacks and
# provider reads can have side effects. Keep those off this list.
READS={}
WRITES={}


def _register(target,module,feature,names):
    for name in names.split():target["abenext_connect."+module+"."+name]=feature


_register(READS,"api",None,"overview")
_register(READS,"setup_progress",None,"status")
_register(READS,"intelligence.assist_api",None,"readiness suggest_mapping")
_register(READS,"intelligence.copy_api",None,"list_copies resolve")
_register(READS,"intelligence.library_share_api",None,"preview")
_register(READS,"intelligence.master_lookup",None,"list_available search exact_items statement_accounts")
_register(READS,"intelligence.approval_api",None,"validate_saved check_duplicates preview_invoice_arithmetic")
_register(READS,"finance.export_preview_api",None,"history")
_register(READS,"finance.transaction_check_api",None,"available history")
_register(READS,"finance.master_preflight_api",None,"history")
_register(READS,"finance.statement_check_api",None,"balance accounts history open_check preview_balance desktop_account_candidates")
_register(READS,"customer_api",None,"customers customer_list companies members eligible_documents grants")
_register(READS,"production_api",None,"readiness")
_register(READS,"finance.setup_api",None,"list_configurations get_configuration check_configuration")
_register(READS,"finance.desktop_preferences",None,"load")
_register(READS,"finance.desktop_probe",None,"window_status status")
_register(READS,"finance.desktop_registration",None,"status")
_register(READS,"finance.desktop_schedule",None,"status")
_register(READS,"finance.snapshot_api",None,"list_snapshots snapshot_rows")
_register(READS,"finance.online_api",None,"status snapshots")
_register(READS,"finance.master_directory_api",None,"latest")
_register(READS,"finance.master_request_api",None,"available queue")
_register(READS,"finance.master_sync_api",None,"records history")
_register(READS,"intelligence.draft_api",None,"list_documents open_document original download_archive")
_register(READS,"intelligence.folder_api",None,"list_folders")
_register(READS,"intelligence.library_api",None,"favorites recycled")
_register(READS,"communications.attachment_api",None,"history")
_register(READS,"communications.delivery_api",None,"history")
_register(READS,"communications.control_api",None,"history licensing")
_register(READS,"communications.call_handoff",None,"history engage_status")
_register(READS,"communications.bot_conversation",None,"history")
_register(READS,"communications.provider_connection_api",None,"load")
_register(READS,"communications.extra_receive_api",None,"status")
_register(READS,"intelligence.approval_api",None,"assignment queue details original")
_register(READS,"files.storage_api",None,"status")
_register(READS,"files.sharefile_api",None,"list_businesses status")
_register(READS,"files.sharefile_import_api",None,"history")
_register(READS,"communications.api",None,"email_accounts channels inbox")
_register(READS,"communications.reply_api",None,"outbox")
_register(READS,"communications.bot_api",None,"load")
_register(READS,"communications.bot_ai_api",None,"load")
_register(READS,"portal_admin",None,"folders requests monitor_submissions audit submission_report branding_settings onboarding welcome_invitation")
_register(READS,"portal_api",None,"access_status companies folders dashboard documents download intake_status submissions submission_history activity")
_register(READS,"intelligence.history_api",None,"recent search timeline version")
_register(READS,"intelligence.ocr_jobs",None,"status preview_page")
_register(READS,"communications.email_api",None,"inbox received_candidates")
_register(READS,"communications.webhook_api",None,"status inbox")
_register(READS,"communications.media_api",None,"history")
_register(READS,"communications.live_twilio",None,"status")
_register(READS,"communications.email_schedule",None,"status")
_register(READS,"sync.scheduler",None,"schedules history")
_register(READS,"files.sharefile_sync_api",None,"approved_originals upload_history sync_settings production_approval_reference")
READ_POSTS={"abenext_connect.communications.email_api.received_candidates",
            "abenext_connect.intelligence.draft_api.download_archive",
            "abenext_connect.intelligence.ocr_jobs.preview_page",
            "abenext_connect.files.sharefile_sync_api.production_approval_reference"}

_register(WRITES,"customer_api","connect.control_center","create_customer delete_customer bind_company add_member revoke_member grant_document revoke_document")
_register(WRITES,"finance.setup_api","connect.finance","save_configuration delete_configuration")
_register(WRITES,"finance.desktop_preferences","connect.finance","save")
_register(WRITES,"finance.snapshot_api","connect.finance","save_snapshot")
_register(WRITES,"finance.master_request_api","connect.finance","submit decide")
_register(WRITES,"finance.master_sync_api","connect.finance","link_record edit_local compare adopt_remote")
READ_POSTS.update({
    "abenext_connect.intelligence.master_lookup.exact_items",
    "abenext_connect.intelligence.master_lookup.statement_accounts",
    "abenext_connect.intelligence.approval_api.check_duplicates",
    "abenext_connect.intelligence.approval_api.preview_invoice_arithmetic",
    "abenext_connect.finance.statement_check_api.preview_balance",
    "abenext_connect.finance.statement_check_api.desktop_account_candidates",
})
_register(WRITES,"intelligence.copy_api","connect.documents","copy_file remove_copy copy_folder")
_register(WRITES,"intelligence.library_share_api","connect.portal","share")
_register(WRITES,"intelligence.draft_api","connect.intelligence","suggest")
_register(WRITES,"intelligence.review_api","connect.intelligence","classify_sample")
_register(WRITES,"finance.export_preview_api","connect.finance","prepare")
_register(WRITES,"finance.master_preflight_api","connect.finance","start")
_register(WRITES,"finance.statement_check_api","connect.finance","check finish_desktop")
_register(WRITES,"intelligence.draft_api","connect.documents","upload save remove_draft")
_register(WRITES,"intelligence.folder_api","connect.documents","create move rename_folder rename_file")
_register(WRITES,"intelligence.library_api","connect.documents","set_favorite recycle restore")
_register(WRITES,"communications.attachment_api","connect.documents","submit")
_register(WRITES,"communications.delivery_api","connect.chat","prepare")
_register(WRITES,"communications.call_handoff","connect.voice","prepare cancel link_call")
_register(WRITES,"communications.bot_conversation","connect.chat","prepare approve_reply")
_register(WRITES,"communications.provider_connection_api","connect.whatsapp","save test_connection")
_register(WRITES,"communications.extra_receive_api","connect.whatsapp","configure")
_register(WRITES,"communications.interactive_api","connect.whatsapp","preview_buttons check_template")
_register(WRITES,"communications.extra_send_api","connect.whatsapp.send","send")
_register(WRITES,"communications.live_twilio","connect.whatsapp","import_message arm disarm")
_register(WRITES,"communications.live_twilio","connect.whatsapp.send","send_reply")
_register(WRITES,"communications.call_handoff","connect.voice","call_details")
_register(WRITES,"intelligence.approval_api","connect.documents","assign revoke submit decide withdraw")
_register(WRITES,"files.storage_api","connect.documents","configure")
_register(WRITES,"communications.api","connect.chat","configure create_sample mark_reviewed delete_channel")
_register(WRITES,"communications.reply_api","connect.whatsapp","prepare")
_register(WRITES,"communications.bot_api","connect.chat","save simulate")
_register(WRITES,"communications.bot_ai_api","connect.chat","save preview")
_register(WRITES,"portal_admin","connect.portal","save_folder place_grant create_request close_request set_due_date prepare_reminder save_branding")
_register(WRITES,"portal_api","connect.portal","upload")
_register(WRITES,"intelligence.history_api","connect.documents","remember")
_register(WRITES,"intelligence.ocr_jobs","connect.intelligence","start")
_register(WRITES,"communications.email_schedule","connect.automation","configure")
_register(WRITES,"communications.email_api","connect.mail","import_received")
_register(WRITES,"communications.webhook_api","connect.whatsapp","configure disable mark_reviewed")
_register(WRITES,"communications.media_api","connect.whatsapp","configure configure_twilio queue")
_register(WRITES,"communications.consent_api","connect.whatsapp","update")
_register(WRITES,"communications.send_api","connect.whatsapp.send","send")
_register(WRITES,"communications.send_api","connect.whatsapp","refresh_twilio_delivery")
WHATSAPP_CALLBACKS={"abenext_connect.communications.webhook_api.receive",
    "abenext_connect.communications.extra_receive_api.receive","abenext_connect.communications.live_twilio.receive"}
_register(WRITES,"sync.scheduler","connect.automation","configure")
_register(WRITES,"files.sharefile_sync_api","connect.files","save_sync_settings sync_preview prepare_upload dispatch_test_upload dispatch_production_upload")
_register(WRITES,"files.sharefile_api","connect.files","configure connect mapping_folders map_folder preview_folder browser_file disconnect")
_register(WRITES,"files.sharefile_import_api","connect.files","import_file")
_register(WRITES,"files.scheduled_export","connect.automation","request cancel")
SHAREFILE_CALLBACK="abenext_connect.files.sharefile_api.callback"
# Existing authorized Online connection only; OAuth exchange, external posting
# and scheduled sync remain blocked until their separate adapters are audited.
_register(WRITES,"finance.online_api","connect.finance","configure connect disconnect begin_capture capture_page")
_register(WRITES,"finance.online_master_preflight_api","connect.finance","prepare")
_register(WRITES,"finance.statement_check_api","connect.finance","check_online")
_register(WRITES,"intelligence.approval_api","connect.finance","validate_online")
_register(WRITES,"finance.online_export_api","connect.finance","prepare dispatch_sandbox dispatch_production")
_register(WRITES,"finance.desktop_write_api","connect.finance","reserve")
_register(WRITES,"finance.desktop_write_session","connect.finance","prepare prepare_production")
_register(READS,"finance.desktop_write_api",None,"history")
_register(READS,"finance.desktop_write_session",None,"production_approval_reference")
READ_POSTS.add("abenext_connect.finance.desktop_write_session.production_approval_reference")
_register(READS,"finance.online_export_api",None,"available history production_approval_reference")
READ_POSTS.add("abenext_connect.finance.online_export_api.production_approval_reference")
ONLINE_CALLBACK="abenext_connect.finance.online_api.callback"
_register(WRITES,"finance.desktop_probe","connect.finance","prepare stop")
_register(WRITES,"finance.desktop_registration","connect.finance","register download_qwc revoke")
_register(WRITES,"finance.desktop_schedule","connect.automation","enable disable")
DESKTOP_SOAP="abenext_connect.finance.desktop_probe.soap"
# Only authenticated cancellation/revocation, never creation or dispatch.
DESKTOP_CANCEL={"abenext_connect.finance.desktop_probe.stop",
    "abenext_connect.finance.desktop_schedule.disable",
    "abenext_connect.finance.desktop_registration.revoke"}


def decision(method,http_method,state,features):
    if method in LICENCE_RPC:return True
    # Static certificate probe and authenticated settlement/close must work
    # after expiry. The SOAP engine checks scope and grants before each query.
    if method==DESKTOP_SOAP:return http_method in ("GET","HEAD","POST")
    if method=="abenext_connect.finance.desktop_write_session.soap":
        # Authenticated close/reconciliation must remain possible on expiry.
        # The session itself checks licence and grant on every dispatch.
        return http_method=="POST"
    if method in DESKTOP_CANCEL:return http_method=="POST"
    if method in WHATSAPP_CALLBACKS:return http_method in ("GET","POST") and state in ("active","grace") and {"connect.whatsapp","connect.chat"}.issubset(features)
    if method==ONLINE_CALLBACK:return http_method=="GET" and state in ("active","grace") and "connect.finance" in features
    if method==SHAREFILE_CALLBACK:return http_method=="GET" and state in ("active","grace") and "connect.files" in features
    if method in READS:return http_method in ("GET","HEAD") or method in READ_POSTS and http_method=="POST"
    return state in ("active","grace") and http_method=="POST" and method in WRITES and WRITES[method] in features


def allowed(feature=None):
    state,p=service.state()
    return state.state in ("active","grace") and p is not None and (feature is None or feature in FEATURES and feature in p["features"])


def require_write(feature=None):
    import frappe
    if not allowed(feature):
        frappe.throw("Connect is read-only. Check or renew the central licence.",frappe.PermissionError)


def scoped_available(feature,customer,company_scope):
    import re
    if not allowed(feature) or any(not isinstance(v,str) or not re.fullmatch(r"[a-f0-9]{64}",v)
            for v in (customer,company_scope)):return False
    try:
        from abenext_connect import customer_api as c
        company=c._active(c._get(c.COMPANY,company_scope))
        owner=c._active(c._get(c.CUSTOMER,customer))
        return company.customer==owner.name
    except Exception:return False


def require_scope(feature,customer,company_scope):
    import frappe
    if not scoped_available(feature,customer,company_scope):
        frappe.throw("Connect licence or company scope unavailable.",frappe.PermissionError)


def generic_document_denied(path,http_method,method,form):
    """Protect Connect resources through standard REST and Desk write routes.

    Normal business reads keep their existing Frappe ACL. Internal signed
    records are accessed only through the dedicated licence service.
    """
    import json
    from urllib.parse import unquote
    doctypes=set()
    for prefix in ("/api/resource/","/api/v1/resource/","/api/v2/document/","/api/v2/doctype/"):
        if path.startswith(prefix):
            doctypes.add(unquote(path[len(prefix):].split("/")[0]))
            break
    generic=method.startswith(("frappe.client.","frappe.desk.form.save.","frappe.desk.form.load.","frappe.desk.reportview."))
    if generic:
        for key in ("doctype","dt","doc","docs"):
            value=form.get(key)
            if isinstance(value,str):
                try:value=json.loads(value)
                except (ValueError,TypeError):
                    if key in ("doctype","dt"):doctypes.add(value)
                    continue
            if isinstance(value,dict) and isinstance(value.get("doctype"),str):
                doctypes.add(value["doctype"])
            if isinstance(value,list):
                for item in value:
                    if isinstance(item,dict) and isinstance(item.get("doctype"),str):
                        doctypes.add(item["doctype"])
            if key in ("doctype","dt") and isinstance(value,str):doctypes.add(value)
    if doctypes & INTERNAL:return True
    return http_method not in ("GET","HEAD","OPTIONS") and any(
        name.startswith("Abenext Connect ") for name in doctypes) and (
            not generic or method.rsplit(".",1)[-1] not in
            ("get","get_list","get_count","get_value","getdoc","get_reportview","get_count_and_filter"))

 
def before_request():
    import frappe
    request=getattr(frappe.local,"request",None)
    if request is None:return
    path=request.path
    method=""
    # v1 aliases, v2 methods and legacy form command dispatch.
    for prefix in ("/api/method/","/api/v1/method/","/api/v2/method/"):
        if path.startswith(prefix):
            method=path[len(prefix):].split("/")[0]
            break
    form=getattr(frappe.local,"form_dict",None) or {}
    # Legacy Frappe cmd dispatch must use the same guard.
    cmd=form.get("cmd")
    for target in (method,cmd):
        if generic_document_denied(path,request.method,target if isinstance(target,str) else "",form):
            frappe.throw("Use the authorized Connect workspace for this operation.",frappe.PermissionError)
    names={x for x in (method,cmd) if isinstance(x,str) and x.startswith("abenext_connect.")}
    if not names:return
    state,p=service.state()
    features=p["features"] if p else ()
    for name in names:
        if not decision(name,request.method,state.state,features):
            frappe.throw("Connect operation is read-only or not yet authorized for v2.",frappe.PermissionError)


def document_event(doc,method=None):
    import frappe
    if doc.doctype in INTERNAL or not doc.doctype.startswith("Abenext Connect "):
        return
    # Schema migration/installation, not a runtime business operation.
    if frappe.flags.in_install or frappe.flags.in_migrate:return
    require_write()

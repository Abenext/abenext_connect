"""Administrator-only ShareFile read diagnostic, no commercial sync grant."""
import hashlib
import secrets
import time
import frappe
from abenext_connect.finance import desktop_probe as probe
from abenext_connect.finance.desktop_probe_protocol import site_origin
from . import sharefile_protocol as sf
from . import sharefile_licensing as licensing

DOCTYPE="Abenext Connect ShareFile Configuration"
STATE="abenext_connect:sharefile_oauth:"


def _key(configuration):
    return hashlib.sha256(configuration.encode()).hexdigest()


def _cfg(name):
    probe._admin()
    return frappe.get_doc(probe.DOCTYPE,name)


def _doc(configuration):
    cfg=_cfg(configuration)
    return frappe.get_doc(DOCTYPE,_key(cfg.name))


def _redirect():
    return site_origin(frappe.conf.get("host_name"),frappe.local.site)+sf.CALLBACK


def _view(doc):
    current=str(frappe.db.get_value(probe.DOCTYPE,doc.configuration,"modified"))==doc.configuration_revision
    secret=doc.get_password("client_secret",raise_exception=False)
    return {"configuration":doc.configuration,"subdomain":doc.subdomain,"client_id":doc.client_id,
            "has_secret":bool(secret),"secret_suffix":sf.secret_suffix(secret),
            "connected":bool(doc.authorized and current),
            "folder_id":doc.folder_id or "","folder_name":doc.folder_name or "",
            "status":doc.test_status if current else "Business configuration changed; reconnect",
            "modified":str(doc.modified),"redirect_uri":_redirect(),"sync_enabled":False}


def _error(exc):
    frappe.throw(str(exc),frappe.ValidationError)


@frappe.whitelist(methods=["GET"])
def list_businesses():
    """Return only list-safe metadata for the caller's readable businesses."""
    from abenext_connect.finance.setup_api import list_configurations
    probe._admin()
    rows=list_configurations()
    if not rows:
        return []
    revisions=frappe.get_list(probe.DOCTYPE,
        filters={"name":["in",[row["name"] for row in rows]]},
        fields=["name","modified"],limit_page_length=len(rows))
    revisions={row["name"]:str(row["modified"]) for row in revisions}
    configs=frappe.get_all(DOCTYPE,
        filters={"name":["in",[_key(name) for name in revisions]]},
        fields=["configuration","configuration_revision","subdomain","authorized","folder_name","modified"],
        limit_page_length=len(revisions)) if revisions else []
    configs={row["configuration"]:row for row in configs}
    result=[]
    for row in rows:
        if row["name"] not in revisions:
            continue
        config=configs.get(row["name"])
        current=bool(config and config["configuration_revision"]==revisions[row["name"]])
        connected=bool(current and config["authorized"])
        connection_status="Not configured" if not config else ("Reconnect required" if not current else ("Authorized" if connected else "Authorization required"))
        result.append({**row,"subdomain":config["subdomain"] if config else "",
            "connection_status":connection_status,"folder_name":config["folder_name"] if connected else "",
            "sharefile_modified":str(config["modified"]) if config else ""})
    return result


@frappe.whitelist(methods=["GET"])
def status(configuration):
    cfg=_cfg(configuration)
    if not frappe.db.exists(DOCTYPE,_key(cfg.name)):
        return {"configuration":cfg.name,"connected":False,"status":"Not configured",
                "redirect_uri":_redirect(),"sync_enabled":False}
    return _view(_doc(cfg.name))


@frappe.whitelist(methods=["POST"])
def configure(configuration,subdomain,client_id,client_secret,confirmation):
    cfg=_cfg(configuration)
    if confirmation!="SHAREFILE_READ_TEST":
        frappe.throw("Confirm read-only ShareFile integration testing.",frappe.ValidationError)
    try:
        subdomain=sf.account_name(subdomain.strip().lower())
        if not isinstance(client_id,str) or not 1<=len(client_id)<=240 or not isinstance(client_secret,str) or not 1<=len(client_secret)<=512:
            raise ValueError("OAuth client ID and secret are required")
        if any(ord(ch)<33 or ord(ch)>126 for ch in client_id+client_secret):
            raise ValueError("Invalid OAuth credential characters")
    except (ValueError,AttributeError) as exc:
        _error(exc)
    with probe._lock():
        key=_key(cfg.name)
        values={"configuration":cfg.name,"configuration_revision":str(cfg.modified),
                "subdomain":subdomain,"client_id":client_id,"client_secret":client_secret,
                "access_token":"","refresh_token":"","control_plane":"","expires_epoch":"",
                "authorized":0,"folder_id":"","folder_name":"","test_status":"Authorization required"}
        if frappe.db.exists(DOCTYPE,key):
            doc=frappe.get_doc(DOCTYPE,key)
            doc.update(values);doc.save(ignore_permissions=True)
        else:
            doc=frappe.get_doc({"doctype":DOCTYPE,"name":key,**values})
            doc.insert(ignore_permissions=True,set_name=key)
        frappe.db.commit()
        return _view(doc)


@frappe.whitelist(methods=["POST"])
def connect(configuration):
    doc=_doc(configuration)
    licensing.scope(doc)
    if not doc.get_password("client_secret",raise_exception=False):
        frappe.throw("Save OAuth credentials first.",frappe.ValidationError)
    if str(frappe.db.get_value(probe.DOCTYPE,doc.configuration,"modified"))!=doc.configuration_revision:
        frappe.throw("Re-save configuration first.",frappe.ValidationError)
    with probe._lock():
        state=secrets.token_hex(32)
        # One current state per company; new request supersedes old state.
        old=probe._cache().get_value(STATE+doc.name+":active")
        if old:probe._cache().delete_value(STATE+old)
        probe._cache().set_value(STATE+state,{"name":doc.name,"modified":str(doc.modified),
                    "user":frappe.session.user},expires_in_sec=600)
        probe._cache().set_value(STATE+doc.name+":active",state,expires_in_sec=600)
    return {"authorize_url":sf.auth_url(doc.client_id,_redirect(),state)}


@frappe.whitelist(methods=["GET"])
def callback():
    probe._admin()
    # Avoid leaking callback code, tokens or provider response in errors.
    state=frappe.request.args.get("state","")
    if not probe._valid(state,64):
        frappe.throw("Invalid ShareFile authorization state.",frappe.ValidationError)
    with probe._lock():
        saved=probe._cache().get_value(STATE+state)
        if not saved or saved["user"]!=frappe.session.user or probe._cache().get_value(STATE+saved["name"]+":active")!=state:
            frappe.throw("Expired ShareFile authorization state.",frappe.ValidationError)
        probe._cache().delete_value(STATE+state)
        probe._cache().delete_value(STATE+saved["name"]+":active")
        doc=frappe.get_doc(DOCTYPE,saved["name"])
        if str(doc.modified)!=saved["modified"] or str(frappe.db.get_value(probe.DOCTYPE,doc.configuration,"modified"))!=doc.configuration_revision:
            frappe.throw("ShareFile configuration changed.",frappe.ValidationError)
        # Only fixed diagnostic codes leave the callback; never include credentials,
        # provider bodies, callback query strings, or exception details.
        stage="signature"
        try:
            secret=doc.get_password("client_secret")
            data=sf.signed_callback(frappe.request.path,frappe.request.query_string,secret)
            stage="account"
            if data["state"]!=state or data["subdomain"]!=doc.subdomain:
                raise ValueError("Unexpected ShareFile account")
            plane=data["apicp"]
            stage="exchange"
            # ShareFile documents these four form parameters for code acquisition.
            with licensing.operation(doc,"oauth-exchange",{"state":state,"plane":plane},operation_id=state):
                response=sf.request_json("POST",sf.origin(doc.subdomain,plane)+"/oauth/token",
                    data={"grant_type":"authorization_code","code":data["code"],"client_id":doc.client_id,
                          "client_secret":secret})
                stage="token"
                access,refresh,expiry=sf.tokens(response,doc.subdomain,plane)
        except Exception:
            frappe.db.rollback()
            frappe.local.response["type"]="redirect"
            frappe.local.response["location"]="/connect-sharefile?oauth_error="+stage
            return
        doc.update({"access_token":access,"refresh_token":refresh,"control_plane":plane,
                    "expires_epoch":str(int(time.time())+expiry),"authorized":1,
                    "folder_id":"","folder_name":"","test_status":"Authorized; map a folder"})
        doc.save(ignore_permissions=True)
        frappe.db.commit()
    frappe.local.response["type"]="redirect"
    frappe.local.response["location"]="/connect-sharefile"


def _access(doc):
    if not doc.authorized or str(frappe.db.get_value(probe.DOCTYPE,doc.configuration,"modified"))!=doc.configuration_revision:
        raise ValueError("Connect the current configuration first")
    if float(doc.expires_epoch or 0)>time.time()+60:
        return doc.get_password("access_token")
    payload=sf.request_json("POST",sf.origin(doc.subdomain,doc.control_plane)+"/oauth/token",
                data={"grant_type":"refresh_token","refresh_token":doc.get_password("refresh_token"),
                      "client_id":doc.client_id,"client_secret":doc.get_password("client_secret")})
    access,refresh,expiry=sf.tokens(payload,doc.subdomain,doc.control_plane)
    doc.update({"access_token":access,"refresh_token":refresh,"expires_epoch":str(int(time.time())+expiry)})
    doc.save(ignore_permissions=True)
    # Commit rotated token immediately, before subsequent read can fail.
    frappe.db.commit()
    return access


@frappe.whitelist(methods=["POST"])
def mapping_folders(configuration,folder_path=None):
    """Administrator-only metadata picker; does not change the saved mapping."""
    probe._admin()
    with probe._lock():
        doc=_doc(configuration)
        try:
            path=sf.mapping_path(folder_path)
            with licensing.operation(doc,"folder-mapping-list",{"path":path}):
                bearer=_access(doc)
                origin=sf.origin(doc.subdomain,doc.control_plane)
                result=sf.mapping_folders(sf.request_json("GET",origin+"/sf/v3/Items?$top=100",bearer=bearer))
                trail=[]
                parent=None
                for identity in path:
                    if not any(row["id"]==identity for row in result["folders"]):
                        raise ValueError("Select a folder from the current folder listing")
                    url=origin+"/sf/v3/Items("+identity+")"
                    if parent:
                        metadata=sf.request_json("GET",url+"/Parent",bearer=bearer)
                        if not isinstance(metadata,dict) or metadata.get("Id")!=parent:
                            raise ValueError("Folder selection changed")
                    trail.append(sf.folder(sf.request_json("GET",url,bearer=bearer),identity))
                    result=sf.mapping_folders(sf.request_json("GET",url+"/Children?$top=100",bearer=bearer))
                    parent=identity
                return {**result,"trail":trail}
        except (ValueError,TypeError) as exc:
            _error(exc)


@frappe.whitelist(methods=["POST"])
def map_folder(configuration,folder_id):
    probe._admin()
    with probe._lock():
        doc=_doc(configuration)
        try:
            identity=sf.item_id(folder_id)
            with licensing.operation(doc,"folder-mapping-verify",{"folder":identity}):
                bearer=_access(doc)
                payload=sf.request_json("GET",sf.origin(doc.subdomain,doc.control_plane)+"/sf/v3/Items("+identity+")",bearer=bearer)
                folder=sf.folder(payload,identity)
        except ValueError as exc:
            _error(exc)
        doc.update({"folder_id":folder["id"],"folder_name":folder["name"],"test_status":"Mapped folder verified"})
        doc.save(ignore_permissions=True);frappe.db.commit()
        return _view(doc)


def _browse_scope(doc, folder_path, bearer, origin):
    """Validate every hop below the mapped root; never remap during browsing."""
    if isinstance(folder_path,str):
        folder_path=frappe.parse_json(folder_path)
    if folder_path is None:
        folder_path=[]
    if not isinstance(folder_path,list) or len(folder_path)>12:
        raise ValueError("Invalid folder navigation")
    identity=sf.item_id(doc.folder_id)
    trail=[{"id":identity,"name":doc.folder_name or "Verified folder"}]
    for value in folder_path:
        child=sf.item_id(value)
        if child in [entry["id"] for entry in trail]:
            raise ValueError("Invalid folder navigation")
        path=origin+"/sf/v3/Items("+child+")"
        parent=sf.request_json("GET",path+"/Parent",bearer=bearer)
        if not isinstance(parent,dict) or parent.get("Id")!=identity:
            raise ValueError("Folder is outside the verified folder")
        entry=sf.folder(sf.request_json("GET",path,bearer=bearer),child)
        trail.append(entry)
        identity=child
    return identity,trail


@frappe.whitelist(methods=["POST"])
def preview_folder(configuration,folder_path=None):
    probe._admin()
    with probe._lock():
        doc=_doc(configuration)
        try:
            with licensing.operation(doc,"folder-preview",{"path":folder_path}):
                bearer=_access(doc)
                origin=sf.origin(doc.subdomain,doc.control_plane)
                identity,trail=_browse_scope(doc,folder_path,bearer,origin)
                result=sf.children(sf.request_json("GET",origin+
                    "/sf/v3/Items("+identity+")/Children?$top=100",bearer=bearer))
        except (ValueError,TypeError) as exc:
            _error(exc)
        return {**result,"trail":trail}


@frappe.whitelist(methods=["POST"])
def browser_file(configuration,remote_id,folder_path=None,mode="download"):
    """Deliver bounded bytes to the authorized browser without local persistence."""
    import base64
    from . import sharefile_transfer as transfer
    from abenext_connect.intelligence import draft_policy as policy
    probe._admin()
    if mode not in ("view","download"):
        frappe.throw("Invalid file action",frappe.ValidationError)
    if frappe.conf.get("abenext_connect_sharefile_download_enabled") is not True:
        frappe.throw("ShareFile browser download is disabled by the server operator.",frappe.ValidationError)
    with probe._lock():
        doc=_doc(configuration)
        try:
            identity=sf.item_id(remote_id)
            with licensing.operation(doc,"file-download",{"file":identity,"path":folder_path,"mode":mode}):
                bearer=_access(doc)
                origin=sf.origin(doc.subdomain,doc.control_plane)
                folder,_=_browse_scope(doc,folder_path,bearer,origin)
                path=origin+"/sf/v3/Items("+identity+")"
                metadata=transfer.file_metadata(sf.request_json("GET",path,bearer=bearer),
                    identity,allow_other_types=mode=="download")
                def verify_parent():
                    parent=sf.request_json("GET",path+"/Parent",bearer=bearer)
                    if not isinstance(parent,dict) or parent.get("Id")!=folder:
                        raise ValueError("File is outside the mapped folder")
                verify_parent()
                listing=sf.children(sf.request_json("GET",origin+"/sf/v3/Items("+folder+")/Children?$top=100",bearer=bearer))
                if not any(row["id"]==identity for row in listing["items"]):
                    raise ValueError("Choose a current file from the mapped folder preview")
                raw=transfer.download(origin,identity,bearer,
                    frappe.conf.get("abenext_connect_sharefile_storage_hosts"),metadata["size"])
                if transfer.file_metadata(sf.request_json("GET",path,bearer=bearer),
                        identity,allow_other_types=mode=="download")!=metadata:
                    raise ValueError("Remote file changed during download")
                verify_parent()
                _browse_scope(doc,folder_path,bearer,origin)
                encoded=base64.b64encode(raw).decode("ascii")
                mime="application/octet-stream"
                if mode=="view":
                    _,mime,_,_=policy.validate_original(metadata["filename"],encoded)
                return {"filename":metadata["filename"],"mime":mime,"content":encoded}
        except (ValueError,TypeError) as exc:
            _error(exc)


@frappe.whitelist(methods=["POST"])
def disconnect(configuration):
    probe._admin()
    with probe._lock():
        doc=_doc(configuration)
        old=probe._cache().get_value(STATE+doc.name+":active")
        if old:probe._cache().delete_value(STATE+old)
        probe._cache().delete_value(STATE+doc.name+":active")
        doc.update({"authorized":0,"access_token":"","refresh_token":"","expires_epoch":"",
                    "control_plane":"","folder_id":"","folder_name":"","test_status":"Disconnected locally"})
        doc.save(ignore_permissions=True);frappe.db.commit()
    return {"connected":False,"status":"Disconnected locally; revoke provider consent in ShareFile if required."}

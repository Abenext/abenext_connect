"""Encrypted site-local installation credentials and verified entitlement cache."""
import json
import re
import uuid
from dataclasses import asdict
import frappe
from abenext_connect import __version__
from . import client, reference as ref

DOCTYPE="Abenext Connect Licence Installation"
NAME="installation"


def lock():
    return frappe.cache().lock("abenext_connect:licence-v2:"+frappe.local.site,timeout=120,blocking_timeout=10)


def domain():
    from urllib.parse import urlsplit
    host=frappe.conf.get("host_name") or frappe.local.site
    parsed=urlsplit(host if "://" in host else "https://"+host)
    if parsed.scheme!="https" or parsed.username or parsed.password or parsed.port or parsed.path not in ("","/") or parsed.query or parsed.fragment:
        raise client.ClientError("Configure the site's public HTTPS hostname")
    return parsed.hostname.encode("idna").decode("ascii").lower()


def row(create=False):
    if frappe.db.exists(DOCTYPE,NAME):
        return frappe.get_doc(DOCTYPE,NAME)
    if not create:return None
    try:site_domain=domain()
    except Exception:site_domain=""  # Public hostname required at activation, not schema install.
    doc=frappe.get_doc({"doctype":DOCTYPE,"name":NAME,"installation_id":str(uuid.uuid4()),"site_domain":site_domain})
    doc.insert(ignore_permissions=True,set_name=NAME)
    frappe.db.commit()
    return doc


def install():
    with lock():row(True)


def me(doc):
    return ref.Installation(client.PRODUCT,domain(),doc.installation_id)


def keys(doc):
    return client.trusted_keys(json.loads(doc.keys_json or "[]")) if doc.keys_json else {}


def state():
    try:
        doc=row()
        if not doc:return ref.LicenceState("read_only","no_entitlement",True,False,0),None
        return client.offline(json.loads(doc.entitlement_json or "null"),keys(doc),me(doc),doc.licence_id,
            int(doc.last_seen_issued_at or 0),int(doc.revocation_epoch or 0))
    except Exception:
        return ref.LicenceState("read_only","invalid_entitlement",True,False,0),None


def _store(doc,envelope,key_rows,licence_id,secret=None):
    p=client.verified_entitlement(envelope,client.trusted_keys(key_rows),me(doc),licence_id,
        int(doc.last_seen_issued_at or 0),int(doc.revocation_epoch or 0))
    doc.update({"licence_id":licence_id,"site_domain":domain(),"keys_json":json.dumps(key_rows),
        "entitlement_json":json.dumps(envelope),"last_seen_issued_at":str(p["issued_at"]),"revocation_epoch":p["revocation_epoch"]})
    if secret is not None:doc.signing_secret=secret
    doc.save(ignore_permissions=True)
    frappe.db.commit()


def identity(doc):
    installation=me(doc)
    return {"product":installation.product,"site_domain":installation.site_domain,"installation_id":installation.installation_id}


def activate(code):
    if not isinstance(code,str) or not re.fullmatch(r"ABX-CONN-(?:[0-9A-HJKMNP-TV-Z]{4}-){2}[0-9A-HJKMNP-TV-Z]{4}",code):
        raise client.ClientError("Enter a Connect activation code")
    with lock():
        doc=row(True)
        if doc.licence_id:raise client.ClientError("Existing activation: refresh licence or contact Abenext")
        key_rows=client.request("keys")["keys"]
        client.trusted_keys(key_rows)
        response=client.request("activate",{**identity(doc),"activation_code":code,"app_version":__version__,"frappe_version":frappe.__version__})
        if not response["ok"]:raise client.ClientError(response["error"]["code"])
        # Activation reply comes from the fixed HTTPS server; keys supplied
        # with the reply are also HTTPS-authenticated. Do not trust caller keys.
        _store(doc,response["entitlement"],response["keys"],response["licence_id"],response["signing_secret"])
    return public_status()


def signed(endpoint,body):
    doc=row()
    if not doc or not doc.licence_id:raise client.ClientError("Activation required")
    response=client.request(endpoint,{**identity(doc),**body},doc.licence_id,doc.get_password("signing_secret"))
    if response.get("entitlement"):
        # First use the cached key set; fetch on key rotation only.
        current=json.loads(doc.keys_json or "[]")
        try:_store(doc,response["entitlement"],current,doc.licence_id)
        except Exception:
            frappe.db.rollback()
            _store(row(),response["entitlement"],client.request("keys")["keys"],doc.licence_id)
    if response.get("ok") is False:raise client.ClientError(response["error"]["code"])
    return response


def refresh():
    with lock():signed("entitlement",{"app_version":__version__})
    return public_status()


def refresh_due():
    s,_=state()
    if not s.needs_refresh:return
    doc=row()
    if not doc or not doc.licence_id:return
    try:refresh()
    except Exception:frappe.db.rollback()


def public_status():
    s,p=state()
    doc=row()
    return {**asdict(s),"product":client.PRODUCT,"activated":bool(doc and doc.licence_id),
        "offline_valid_until":p["offline_valid_until"] if p else None,
        "refresh_after":p["refresh_after"] if p else None,
        "meters":p["meters"] if p else {},
        "paid_through":p["paid_through"] if p else None,
        "grace_until":p["grace_until"] if p else None,"features":p["features"] if p else [],
        "plan":p["plan"] if p else None}

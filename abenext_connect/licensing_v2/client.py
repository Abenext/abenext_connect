"""HTTPS transport and offline evaluation; no network on import."""
import base64
import json
import secrets
import time
from . import reference as ref
from .validation import validate

PRODUCT="abenext_connect"
BASE="https://abenext.com/api/method/abenext_server.api_v2."


class ClientError(Exception):
    pass


def trusted_keys(rows):
    validate("keys-response",{"keys":rows})
    keys={}
    for row in rows:
        kid=row["kid"]
        if kid.startswith("test-") or kid in keys or len(base64.b64decode(row["public_key"],validate=True))!=32:
            raise ClientError("Untrusted central key set")
        keys[kid]=row["public_key"]
    return keys


def verified_entitlement(envelope,keys,me,licence_id,last_seen=0,last_epoch=0):
    if any(k.startswith("test-") for k in keys):raise ClientError("Test key refused")
    validate("signed-envelope",envelope)
    p=ref.verify_envelope(envelope,keys,"entitlement")
    validate("entitlement-payload",p)
    if (p["product"],p["site_domain"],p["installation_id"],p["aud"],p["licence_id"]) != (
        me.product,me.site_domain,me.installation_id,me.installation_id,licence_id):
        raise ClientError("Entitlement identity mismatch")
    if p["issued_at"]<last_seen or p["revocation_epoch"]<last_epoch:
        raise ClientError("Entitlement rollback refused")
    if not p["issued_at"]<=p["refresh_after"]<=p["offline_valid_until"]<=p["issued_at"]+7*86400:
        raise ClientError("Entitlement lifetime differs")
    return p


def offline(envelope,keys,me,licence_id,last_seen=0,last_epoch=0,now=None):
    try:
        if not envelope:return ref.evaluate_entitlement(None,{},me,now=now),None
        p=verified_entitlement(envelope,keys,me,licence_id,last_seen,last_epoch)
        return ref.evaluate_entitlement(envelope,keys,me,now=now,last_seen_issued_at=last_seen),p
    except Exception:
        return ref.LicenceState("read_only","invalid_entitlement",True,False,last_epoch),None


def request(endpoint,body=None,licence_id=None,secret=None):
    import requests
    if endpoint not in ("activate","entitlement","grant","settle","keys","catalogue"):
        raise ClientError("Unsupported central endpoint")
    try:
        if body is None:
            method="GET";raw=None;headers={"Accept":"application/json"}
        else:
            body={**body,"timestamp":int(time.time()),"nonce":secrets.token_urlsafe(18)}
            validate(endpoint+"-request",body)
            if endpoint=="activate":
                raw=ref.canonical(body);headers={"Content-Type":"application/json"}
            else:
                if not licence_id or not secret:raise ClientError("Activation required")
                raw,headers=ref.signed_request(body,licence_id,secret)
            method="POST"
        if raw is not None and len(raw)>65536:raise ClientError("Central request too large")
        # No ambient proxy, netrc credentials or environment CA overrides.
        # Use the fixed HTTPS endpoint and requests' default verified TLS.
        deadline=time.monotonic()+35
        with requests.Session() as session:
            session.trust_env=False
            with session.request(method,BASE+endpoint,data=raw,headers=headers,timeout=(5,15),allow_redirects=False,stream=True,verify=True) as response:
                if 300<=response.status_code<400:raise ClientError("Central redirect refused")
                data=bytearray()
                for chunk in response.iter_content(16384):
                    if time.monotonic()>deadline:raise ClientError("Central response deadline exceeded")
                    data.extend(chunk)
                    if len(data)>256*1024:raise ClientError("Central reply too large")
                if time.monotonic()>deadline:raise ClientError("Central response deadline exceeded")
                message=json.loads(data)["message"]
                if isinstance(message,dict) and message.get("ok") is False:
                    return validate("error-response",message)
                if not response.ok:raise ClientError("Central service unavailable")
                return validate(endpoint+"-response",message)
    except ClientError:
        raise
    except Exception:
        raise ClientError("Central service unavailable or invalid response") from None


def checked_grant(envelope,keys,me,licence_id,customer_id,operation,epoch,now=None):
    if any(k.startswith("test-") for k in keys):raise ClientError("Test key refused")
    validate("signed-envelope",envelope)
    p=ref.check_grant(envelope,keys,me,feature=operation["feature"],action=operation["action"],
        operation_id=operation["operation_id"],scope=operation["scope_digest"],
        payload=operation["payload_digest"],current_epoch=epoch,now=now)
    validate("grant-payload",p)
    if p["licence_id"]!=licence_id or p["customer_id"]!=customer_id or p["meter"]!=operation.get("meter") or p["units"]!=operation.get("units",0) or not 0<p["expires_at"]-p["issued_at"]<=120:
        raise ClientError("Grant binding or lifetime differs")
    return p

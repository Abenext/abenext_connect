"""Standard ShareFile upload transport primitives.

No public API or scheduler calls transmit(). It is an internal candidate
for the future entitlement-checked, durably journaled dispatcher.
"""
import hashlib
import time
import unicodedata
from urllib.parse import urlencode
from . import sharefile_protocol as sf
from . import sharefile_transfer as transfer
from .integrity import safe_name
from abenext_connect.intelligence.draft_policy import MAX_FILE


def normalized_name(name):
    return unicodedata.normalize("NFC",safe_name(name)).casefold()


def preflight(filename, listing):
    name=normalized_name(filename)
    if not isinstance(listing,dict) or listing.get("more") is not False or not isinstance(listing.get("items"),list):
        raise ValueError("Complete bounded folder inventory required; no upload prepared")
    for item in listing["items"]:
        if normalized_name(item["name"])==name:
            raise ValueError("Same-name remote item exists; review conflict, never overwrite")
    return True


def request_path(folder,filename,size):
    folder=sf.item_id(folder)
    filename=safe_name(filename)
    if type(size) is not int or not 0<size<=MAX_FILE:
        raise ValueError("File exceeds upload size bound")
    return "/sf/v3/Items("+folder+")/Upload?"+urlencode({
        "method":"standard","raw":"false","fileName":filename,"fileSize":size,
        "overwrite":"false","canResume":"false","notify":"false"})


def specification(payload,hosts):
    if not isinstance(payload,dict) or str(payload.get("Method","")).lower()!="standard":
        raise ValueError("Only Standard upload supported")
    if any(payload.get(k) for k in ("IsDuplicateFileName","IsResume","PrepareUri","FinishUri")):
        raise ValueError("Conflict, resumed or multistep upload unsupported")
    url=payload.get("ChunkUri")
    host=transfer.allowed_storage(url,hosts)
    return url,host


def transmit(spec,hosts,filename,mime,raw,digest):
    """Internal primitive, not a dispatch authorization.

    Caller must durably mark Unknown outcome before POST; every error after
    this call starts is potentially ambiguous. Success is only an upload
    acknowledgement. Read back and verify remote identity and content before
    recording completion. No automatic retry.
    """
    import requests
    filename=safe_name(filename)
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_FILE or hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError("Original bytes changed")
    url,host=specification(spec,hosts)
    transfer.public_dns(host)
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.post(url,files={"Filedata":(filename,raw,mime)},timeout=(4,12),
                              allow_redirects=False,stream=True) as response:
                body=b""; deadline=time.monotonic()+12
                for chunk in response.iter_content(1024):
                    body+=chunk
                    if len(body)>4096 or time.monotonic()>deadline:
                        raise ValueError("Ambiguous upload acknowledgement")
                if response.status_code!=200 or body.strip() not in (b"",b"OK"):
                    raise ValueError("Ambiguous upload acknowledgement")
        return {"status":"Acknowledged; read-back required","verified":False}
    except (ValueError,requests.RequestException,OSError):
        raise ValueError("Upload outcome unknown; reconcile before retry") from None

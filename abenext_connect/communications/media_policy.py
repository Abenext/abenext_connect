"""Meta signed document/image evidence and bounded authenticated media reads."""
import base64
import hashlib
import json
import re
import time
from urllib.parse import urlencode
from abenext_connect.intelligence.draft_policy import MAX_FILE,validate_original

TYPES={"application/pdf":".pdf","image/png":".png","image/jpeg":".jpg"}


def digest(value):
    if not isinstance(value,str):raise ValueError("Missing media checksum")
    if re.fullmatch(r"[0-9a-fA-F]{64}",value):return value.lower()
    try:raw=base64.b64decode(value,validate=True)
    except ValueError:raise ValueError("Invalid media checksum") from None
    if len(raw)!=32:raise ValueError("Invalid media checksum")
    return raw.hex()


def identifier(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{5,32}",value):raise ValueError("Invalid Meta media identity")
    return value


def reference(msg):
    typ=msg.get("type")
    if typ not in ("document","image"):return None
    data=msg.get(typ)
    if not isinstance(data,dict):raise ValueError("Invalid media descriptor")
    mime=data.get("mime_type")
    if mime not in TYPES:return None
    mid=identifier(data.get("id"))
    ref=msg.get("id");sender=msg.get("from")
    if not isinstance(ref,str) or not re.fullmatch(r"[A-Za-z0-9_.=+-]{1,240}",ref) or not isinstance(sender,str) or not re.fullmatch(r"[1-9][0-9]{7,14}",sender):
        raise ValueError("Invalid signed media source")
    # Derive safe file name; do not trust arbitrary provider filename.
    return {"provider_message_id":ref,"sender_address":"+"+sender,"media_id":mid,
            "media_type":mime,"content_digest":digest(data.get("sha256")),"filename":"whatsapp-"+mid+TYPES[mime]}


def version(value):
    if not isinstance(value,str) or not re.fullmatch(r"v[1-9][0-9]\.0",value):raise ValueError("Select operator-approved Graph version")
    return value


def metadata(data,receipt):
    if not isinstance(data,dict) or data.get("id")!=receipt["media_id"] or data.get("messaging_product")!="whatsapp" or data.get("mime_type")!=receipt["media_type"] or digest(data.get("sha256"))!=receipt["content_digest"]:
        raise ValueError("Meta metadata differs from signed receipt")
    size=data.get("file_size")
    if isinstance(size,str) and size.isascii() and size.isdecimal() and len(size)<=10:size=int(size)
    if type(size) is not int or not 0<size<=MAX_FILE:raise ValueError("Media size outside allowed bound")
    url=data.get("url")
    from abenext_connect.files.sharefile_transfer import allowed_storage
    allowed_storage(url,["lookaside.fbsbx.com"])
    return url,size


def _get(url,token,limit):
    import requests
    from urllib.parse import urlsplit
    from abenext_connect.files.sharefile_transfer import allowed_storage,public_dns
    host=allowed_storage(url,["graph.facebook.com","lookaside.fbsbx.com"])
    public_dns(host)
    if not isinstance(token,str) or not 16<=len(token)<=4096 or any(ord(ch)<33 or ord(ch)>126 for ch in token):
        raise ValueError("Invalid media credential")
    with requests.Session() as session:
        session.trust_env=False
        with session.get(url,headers={"Authorization":"Bearer "+token,"Accept-Encoding":"identity"},timeout=(4,6),allow_redirects=False,stream=True) as response:
            if response.status_code!=200 or response.headers.get("Content-Encoding","identity").lower()!="identity":
                raise ValueError("Media response rejected")
            chunks=[];size=0;deadline=time.monotonic()+12
            for chunk in response.iter_content(65536):
                size+=len(chunk)
                if size>limit or time.monotonic()>deadline:raise ValueError("Media response exceeded bound")
                chunks.append(chunk)
            return b"".join(chunks),response.headers.get("Content-Type","").split(";")[0].lower()


def download(receipt,phone_id,graph_version,token,getter=None):
    getter=getter or _get
    url="https://graph.facebook.com/"+version(graph_version)+"/"+identifier(receipt["media_id"])+"?"+urlencode({"phone_number_id":identifier(phone_id)})
    body,_=getter(url,token,65536)
    remote,size=metadata(json.loads(body),receipt)
    raw,mime=getter(remote,token,size)
    if len(raw)!=size or mime!=receipt["media_type"] or hashlib.sha256(raw).hexdigest()!=receipt["content_digest"]:
        raise ValueError("Media bytes differ from signed receipt")
    return validate_original(receipt["filename"],base64.b64encode(raw).decode("ascii"))

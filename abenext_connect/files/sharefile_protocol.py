"""ShareFile commercial-cloud OAuth and bounded read-only API protocol.

URLs are constructed from validated account/control-plane values only.
No arbitrary redirects, server-side URL input or bearer-token forwarding.
"""
import base64
import hashlib
import hmac
import json
import re
from urllib.parse import parse_qsl, urlencode
import time

PLANES=("sharefile.com","sf-api.com")
CALLBACK="/api/method/abenext_connect.files.sharefile_api.callback"
MAX_JSON=1024*1024


def account_name(value):
    if not isinstance(value,str) or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",value):
        raise ValueError("Enter the ShareFile account subdomain only.")
    return value


def origin(account,plane):
    if plane not in PLANES:
        raise ValueError("Unsupported ShareFile control plane")
    return "https://"+account_name(account)+"."+plane


def item_id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[A-Za-z0-9-]{5,100}",value):
        raise ValueError("Invalid ShareFile item ID")
    return value


def auth_url(client_id,redirect,state):
    return "https://secure.sharefile.com/oauth/authorize?"+urlencode({
        "response_type":"code","client_id":client_id,"redirect_uri":redirect,"state":state})


def signed_callback(path,raw_query,secret):
    if path!=CALLBACK or not isinstance(raw_query,bytes) or len(raw_query)>8192:
        raise ValueError("Invalid callback")
    raw=raw_query.decode("ascii")
    pairs=parse_qsl(raw,keep_blank_values=True,strict_parsing=True,max_num_fields=20)
    if len({key for key,value in pairs})!=len(pairs):
        raise ValueError("Duplicate callback parameter")
    data=dict(pairs)
    if not all(data.get(k) for k in ("code","state","h","subdomain","apicp","appcp")):
        raise ValueError("Incomplete authorization")
    if data.get("error"):
        raise ValueError("Authorization denied")
    unsigned="&".join(part for part in raw.split("&") if part.split("=",1)[0]!="h")
    mac=base64.b64encode(hmac.new(secret.encode(),(path+"?"+unsigned).encode(),hashlib.sha256).digest()).decode()
    if not hmac.compare_digest(mac,data["h"]):
        raise ValueError("Invalid ShareFile callback signature")
    origin(data["subdomain"],data["apicp"])
    if data["appcp"]!="sharefile.com":
        raise ValueError("Unsupported account control plane")
    return data


def tokens(payload,account,plane):
    if not isinstance(payload,dict) or payload.get("subdomain")!=account or payload.get("apicp")!=plane or payload.get("appcp")!="sharefile.com":
        raise ValueError("Token account mismatch")
    access,refresh=payload.get("access_token"),payload.get("refresh_token")
    for value in (access,refresh):
        if not isinstance(value,str) or not 1<=len(value)<=16384 or any(ord(ch)<33 or ord(ch)>126 for ch in value):
            raise ValueError("Invalid provider token")
    if str(payload.get("token_type","")).lower()!="bearer":
        raise ValueError("Unexpected token type")
    expiry=payload.get("expires_in")
    if type(expiry) is not int or not 1<=expiry<=604800:
        raise ValueError("Invalid token expiry")
    return access,refresh,expiry


def request_json(method,url,*,data=None,bearer=None):
    # Internal callers use only origin() and fixed paths, not user-supplied URLs.
    import requests
    headers={"Accept":"application/json"}
    if bearer:
        headers["Authorization"]="Bearer "+bearer
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.request(method,url,data=data,headers=headers,timeout=(4,6),
                                 allow_redirects=False,stream=True) as response:
                if response.status_code!=200:
                    raise ValueError("ShareFile request unsuccessful")
                chunks=[]
                size=0
                deadline=time.monotonic()+12
                for chunk in response.iter_content(16384):
                    size+=len(chunk)
                    if size>MAX_JSON or time.monotonic()>deadline:
                        raise ValueError("ShareFile response exceeds limit")
                    chunks.append(chunk)
                return json.loads(b"".join(chunks))
    except (requests.RequestException,UnicodeError,ValueError):
        # Do not propagate request URLs, body, authorization headers or tokens.
        raise ValueError("ShareFile request failed or response was invalid") from None


def folder(payload,expected):
    if not isinstance(payload,dict):
        raise ValueError("Invalid folder response")
    identity=item_id(payload.get("Id"))
    if identity!=expected:
        raise ValueError("Folder identity differs")
    # ShareFile OData resource type metadata; reject unknown/connector objects.
    metadata=str(payload.get("odata.metadata",""))
    typ=str(payload.get("odata.type",""))
    if not (metadata.endswith("/ShareFile.Api.Models.Folder@Element") or
            metadata.endswith("#Items/ShareFile.Api.Models.Folder@Element") or
            typ in ("ShareFile.Api.Models.Folder","#ShareFile.Api.Models.Folder")):
        raise ValueError("Provider did not identify a normal ShareFile folder")
    name=payload.get("Name")
    if not isinstance(name,str) or not 1<=len(name)<=240:
        raise ValueError("Invalid folder name")
    return {"id":identity,"name":name}


def children(payload):
    if not isinstance(payload,dict) or not isinstance(payload.get("value"),list) or len(payload["value"])>100:
        raise ValueError("Invalid bounded folder listing")
    seen=set()
    result=[]
    for row in payload["value"]:
        if not isinstance(row,dict):
            raise ValueError("Invalid folder child")
        identity=item_id(row.get("Id"))
        name=row.get("Name")
        if identity in seen or not isinstance(name,str) or not 1<=len(name)<=240:
            raise ValueError("Invalid or duplicated child")
        seen.add(identity)
        typ=str(row.get("odata.type") or row.get("@odata.type") or "")
        if not typ:
            metadata=str(row.get("odata.metadata") or row.get("@odata.context") or "")
            for kind in ("File","Folder"):
                if metadata.endswith("/ShareFile.Api.Models."+kind+"@Element"):
                    typ="ShareFile.Api.Models."+kind
                    break
        def display_text(value, limit=240):
            return value[:limit] if isinstance(value,str) else ""
        size=row.get("FileSizeBytes")
        if type(size) is not int or size<0:
            kb=row.get("FileSizeInKB")
            size=kb*1024 if type(kb) is int and kb>=0 else None
        creator=" ".join(part for part in (
            display_text(row.get("CreatorFirstName"),120),
            display_text(row.get("CreatorLastName"),120)) if part)
        result.append({"id":identity,"name":name,
                       "type":typ.rsplit(".",1)[-1] if typ else "Unknown",
                       "size":size,
                       "last_modified":display_text(row.get("ProgenyEditDate") or row.get("LastModifiedDate"),80),
                       "modified_by":display_text(row.get("LastActivityUserNameShort")),
                       "creator":creator})
    return {"items":result,"preview_only":True,
            "more":bool(payload.get("odata.nextLink") or payload.get("@odata.nextLink") or len(result)>=100)}


def secret_suffix(value):
    """Display only a six-character tail of a saved, sufficiently long secret."""
    if not isinstance(value,str) or len(value)<=6:
        return ""
    return value[-6:]


def mapping_folders(payload):
    """Expose only ordinary folder names and IDs, not files or provider URLs."""
    result=children(payload)
    return {"folders":[{"id":row["id"],"name":row["name"]}
                       for row in result["items"] if row["type"]=="Folder"],
            "more":result["more"]}


def mapping_path(value):
    if value is None:
        return []
    if not isinstance(value,list) or len(value)>6:
        raise ValueError("Invalid folder selection path")
    path=[item_id(part) for part in value]
    if len(set(path))!=len(path):
        raise ValueError("Invalid folder selection path")
    return path

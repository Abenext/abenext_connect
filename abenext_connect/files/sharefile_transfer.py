"""Bounded ShareFile direct-child download for trusted test documents.

Only provider-issued HTTPS redirects to explicitly operator-approved public
storage hosts. No forwarded bearer/cookies, arbitrary URL input or chained
redirects. Deployment must enforce public-only egress at network level.
"""
import hashlib
import ipaddress
import socket
import time
from urllib.parse import urlsplit
from pathlib import PurePath
from . import sharefile_protocol as sf
from .integrity import safe_name
from abenext_connect.intelligence.draft_policy import MAX_FILE, MIME_TYPES


def file_metadata(payload, expected, *, allow_other_types=False):
    if not isinstance(payload,dict) or sf.item_id(payload.get("Id"))!=expected:
        raise ValueError("File identity mismatch")
    typ=payload.get("odata.type","")
    metadata=str(payload.get("odata.metadata",""))
    if typ not in ("ShareFile.Api.Models.File","#ShareFile.Api.Models.File") and not metadata.endswith("/ShareFile.Api.Models.File@Element"):
        raise ValueError("Only ordinary ShareFile files are supported")
    filename=safe_name(payload.get("FileName") or payload.get("Name"))
    if not allow_other_types and PurePath(filename).suffix.lower() not in MIME_TYPES:
        raise ValueError("Supported accounting imports: PDF, JPG, JPEG, PNG, XLSX, XLS and CSV")
    size=payload.get("FileSizeBytes")
    if type(size) is not int or not 0<size<=MAX_FILE:
        raise ValueError("File exceeds 5 MiB diagnostic limit")
    stream=sf.item_id(payload.get("StreamID"))
    if payload.get("HasPendingDeletion") or payload.get("IsHidden") or payload.get("IsQuarantined"):
        raise ValueError("Unavailable or quarantined file")
    return {"id":expected,"stream":stream,"filename":filename,"size":size}


def parent_matches(payload, folder):
    if not isinstance(payload,dict) or payload.get("Id")!=folder:
        raise ValueError("File is outside the mapped folder")
    return sf.folder(payload,folder)


def allowed_storage(url, hosts):
    if not isinstance(url,str) or len(url)>8192 or any(ord(c)<33 or ord(c)>126 for c in url):
        raise ValueError("Invalid storage redirect")
    parsed=urlsplit(url)
    host=parsed.hostname
    if (parsed.scheme!="https" or not host or parsed.username or parsed.password
            or parsed.port not in (None,443) or parsed.fragment
            or not isinstance(hosts,list) or host not in hosts):
        raise ValueError("Storage host not approved")
    # Exact host allowlist only. No arbitrary IP literal or wildcard.
    if not all(part and part.replace("-","").isalnum() for part in host.split(".")) or "." not in host:
        raise ValueError("Invalid storage host")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("IP literal not allowed")
    return host


def public_dns(host):
    try:
        addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
        if not addresses or not all(ipaddress.ip_address(row[4][0]).is_global for row in addresses):
            raise ValueError("Storage endpoint is not public")
    except (OSError,ValueError):
        raise ValueError("Storage DNS validation failed") from None


def download(origin, identity, bearer, hosts, expected_size):
    import requests
    identity=sf.item_id(identity)
    if type(expected_size) is not int or not 0<expected_size<=MAX_FILE:
        raise ValueError("Invalid file size")
    if not isinstance(hosts,list) or not hosts:
        raise ValueError("Operator must approve ShareFile storage hosts")
    try:
        with requests.Session() as api:
            api.trust_env=False
            with api.get(origin+"/sf/v3/Items("+identity+")/Download?redirect=true&includeDeleted=false&includeAllVersions=false&forQuarantinedFiles=false",
                         headers={"Authorization":"Bearer "+bearer},timeout=(4,6),allow_redirects=False,stream=True) as response:
                if response.status_code!=302:
                    raise ValueError("Expected provider storage redirect")
                url=response.headers.get("Location")
        host=allowed_storage(url,hosts)
        public_dns(host)
        # New session: no provider credentials, cookies or redirect chains.
        with requests.Session() as storage:
            storage.trust_env=False
            with storage.get(url,headers={"Accept-Encoding":"identity"},timeout=(4,6),allow_redirects=False,stream=True) as response:
                if response.status_code!=200 or response.headers.get("Content-Encoding","identity").lower()!="identity":
                    raise ValueError("Storage download failed")
                length=response.headers.get("Content-Length")
                if length is not None and (not length.isdecimal() or int(length)!=expected_size):
                    raise ValueError("Download length differs")
                chunks=[]; size=0; deadline=time.monotonic()+12
                for chunk in response.iter_content(65536):
                    size+=len(chunk)
                    if size>expected_size or time.monotonic()>deadline:
                        raise ValueError("Download exceeded bounds")
                    chunks.append(chunk)
                if size!=expected_size:
                    raise ValueError("Incomplete download")
                return b"".join(chunks)
    except (requests.RequestException,ValueError,OSError):
        raise ValueError("ShareFile download failed; verify approved storage host and file access") from None


def relation(previous, current_digest, current_id):
    """Never silently replace an earlier version or overwrite a local draft."""
    if previous is None:
        return "Imported new file"
    if previous["digest"]==current_digest:
        return "Same content" if previous["id"]==current_id else "New remote version; same content"
    return "New remote version; retained prior copy" if previous["id"]!=current_id else "Version identity conflict"

"""Internal no-overwrite upload adapter; independent remote bytes verification."""
import hashlib
from . import sharefile_protocol as sf,sharefile_upload as upload,sharefile_transfer as transfer

def listing(origin,folder,bearer):
    return sf.children(sf.request_json("GET",origin+"/sf/v3/Items("+sf.item_id(folder)+")/Children?$top=100",bearer=bearer))

def create(origin,folder,bearer,hosts,filename,mime,raw,digest,*,before_transmit=None):
    upload.preflight(filename,listing(origin,folder,bearer))
    spec=sf.request_json("GET",origin+upload.request_path(folder,filename,len(raw)),bearer=bearer)
    if before_transmit is not None:before_transmit()
    return upload.transmit(spec,hosts,filename,mime,raw,digest)

def read_back(origin,folder,bearer,hosts,filename,raw,digest):
    items=listing(origin,folder,bearer)
    if items["more"]:raise ValueError("Incomplete inventory")
    matching=[r for r in items["items"] if upload.normalized_name(r["name"])==upload.normalized_name(filename)]
    if len(matching)!=1:raise ValueError("Unique remote file not found")
    identity=sf.item_id(matching[0]["id"])
    path=origin+"/sf/v3/Items("+identity+")"
    metadata=transfer.file_metadata(sf.request_json("GET",path,bearer=bearer),identity)
    transfer.parent_matches(sf.request_json("GET",path+"/Parent",bearer=bearer),folder)
    if metadata["filename"]!=filename or metadata["size"]!=len(raw):raise ValueError("Remote identity differs")
    actual=transfer.download(origin,identity,bearer,hosts,len(raw))
    if actual!=raw or hashlib.sha256(actual).hexdigest()!=digest:raise ValueError("Remote bytes differ")
    if transfer.file_metadata(sf.request_json("GET",path,bearer=bearer),identity)!=metadata:raise ValueError("Remote version changed")
    transfer.parent_matches(sf.request_json("GET",path+"/Parent",bearer=bearer),folder)
    return {"verified":True,"id":identity,"stream":metadata["stream"]}

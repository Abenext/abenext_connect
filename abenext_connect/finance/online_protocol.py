"""Intuit OAuth and bounded read-only Online master collection.

Online IDs and SyncTokens are not Desktop ListIDs/EditSequences.
No arbitrary query, realm, URL or financial mutation accepted.
"""
import json
import re
import time
import hashlib
from urllib.parse import urlencode,parse_qsl

AUTHORIZE="https://appcenter.intuit.com/connect/oauth2"
TOKEN="https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer"
CALLBACK="/api/method/abenext_connect.finance.online_api.callback"
BASES={"Sandbox":"https://sandbox-quickbooks.api.intuit.com","Production":"https://quickbooks.api.intuit.com"}
KINDS=("Customer","Vendor","Account","Item")
PAGE=50
MAX_ROWS=2000
MAX_BYTES=2*1024*1024


def realm(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{1,30}",value):
        raise ValueError("Enter the exact QuickBooks Online company ID")
    return value


def credential(value):
    if not isinstance(value,str) or not 1<=len(value)<=512 or any(ord(c)<33 or ord(c)>126 for c in value):
        raise ValueError("Invalid OAuth credential")
    return value


def authorize(client_id,redirect,state):
    return AUTHORIZE+"?"+urlencode({"client_id":credential(client_id),"response_type":"code",
        "scope":"com.intuit.quickbooks.accounting","redirect_uri":redirect,"state":state})


def callback_params(raw,expected_state,expected_realm):
    if not isinstance(raw,bytes) or len(raw)>8192:
        raise ValueError("Invalid callback")
    pairs=parse_qsl(raw.decode("ascii"),keep_blank_values=True,strict_parsing=True,max_num_fields=12)
    if len(dict(pairs))!=len(pairs):
        raise ValueError("Duplicate callback parameter")
    p=dict(pairs)
    if p.get("error") or p.get("state")!=expected_state or realm(p.get("realmId"))!=expected_realm:
        raise ValueError("Authorization or company mismatch")
    return credential(p.get("code"))


def tokens(data):
    if not isinstance(data,dict) or str(data.get("token_type","")).lower()!="bearer":
        raise ValueError("Invalid token response")
    values=[data.get("access_token"),data.get("refresh_token")]
    if any(not isinstance(v,str) or not 1<=len(v)<=16384 or any(ord(c)<33 or ord(c)>126 for c in v) for v in values):
        raise ValueError("Invalid token")
    expiry=data.get("expires_in")
    if type(expiry) is not int or not 1<=expiry<=86400:
        raise ValueError("Invalid token expiry")
    return (*values,expiry)


def _json(method,url,*,auth=None,data=None,bearer=None):
    import requests
    headers={"Accept":"application/json"}
    if bearer:
        headers["Authorization"]="Bearer "+bearer
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.request(method,url,headers=headers,auth=auth,data=data,
                    timeout=(4,6),allow_redirects=False,stream=True) as response:
                if response.status_code!=200:
                    raise ValueError("Intuit request rejected")
                chunks=[];size=0;deadline=time.monotonic()+10
                for chunk in response.iter_content(16384):
                    size+=len(chunk)
                    if size>MAX_BYTES or time.monotonic()>deadline:
                        raise ValueError("Intuit response exceeded bounds")
                    chunks.append(chunk)
                result=json.loads(b"".join(chunks))
                if not isinstance(result,dict) or "Fault" in result:
                    raise ValueError("Invalid Intuit response")
                return result
    except (ValueError,requests.RequestException,UnicodeError):
        raise ValueError("Intuit request failed. Verify authorization and company access.") from None


def exchange(client_id,secret,code,redirect):
    return tokens(_json("POST",TOKEN,auth=(credential(client_id),credential(secret)),
        data={"grant_type":"authorization_code","code":credential(code),"redirect_uri":redirect}))


def refresh(client_id,secret,refresh_token):
    return tokens(_json("POST",TOKEN,auth=(credential(client_id),credential(secret)),
        data={"grant_type":"refresh_token","refresh_token":refresh_token}))


def base(environment,company):
    if environment not in BASES:
        raise ValueError("Invalid QuickBooks environment")
    return BASES[environment]+"/v3/company/"+realm(company)


def company_info(environment,company,bearer,expected):
    result=_json("GET",base(environment,company)+"/companyinfo/"+company,bearer=bearer)
    info=result.get("CompanyInfo")
    if not isinstance(info,dict) or not isinstance(info.get("CompanyName"),str):
        raise ValueError("Missing company information")
    actual=info["CompanyName"].strip()
    if not actual or actual.casefold()!=expected.strip().casefold():
        raise ValueError("QuickBooks company name differs from saved company hint")
    return actual


def query(kind,start):
    if kind not in KINDS or type(start) is not int or not 1<=start<=MAX_ROWS+1:
        raise ValueError("Invalid master page")
    return "SELECT * FROM "+kind+" WHERE Active IN (true,false) ORDERBY Id STARTPOSITION "+str(start)+" MAXRESULTS "+str(PAGE)


def page(environment,company,bearer,kind,start):
    response=_json("GET",base(environment,company)+"/query?"+urlencode({"query":query(kind,start)}),bearer=bearer)
    return parse_page(response,kind,start)


def _text(value,limit,required=True):
    if not isinstance(value,str) or len(value)>limit or (required and not value.strip()) or any(ord(c)<32 or ord(c)==127 for c in value):
        raise ValueError("Invalid master identity")
    return value


def parse_page(response,kind,start):
    query(kind,start)
    data=response.get("QueryResponse") if isinstance(response,dict) else None
    if not isinstance(data,dict):
        raise ValueError("Missing query response")
    rows=data.get(kind,[])
    if not isinstance(rows,list) or len(rows)>PAGE:
        raise ValueError("Invalid result page")
    if rows and data.get("startPosition")!=start:
        raise ValueError("Unexpected page position")
    result=[]
    for row in rows:
        if not isinstance(row,dict) or type(row.get("Active")) is not bool:
            raise ValueError("Invalid entity status")
        identity=_text(row.get("Id"),30)
        revision=_text(row.get("SyncToken"),30)
        if not identity.isascii() or not identity.isdecimal() or not revision.isascii() or not revision.isdecimal():
            raise ValueError("Invalid Online ID or SyncToken")
        name=_text(row.get("FullyQualifiedName") or row.get("DisplayName") or row.get("Name"),256)
        result.append({"kind":kind,"id":identity,"sync_token":revision,"name":name,"active":row["Active"],
            "type":_text(row.get("AccountType") if kind=="Account" else row.get("Type") if kind=="Item" else "",80,False)})
    if len({r["id"] for r in result})!=len(result):
        raise ValueError("Duplicate entity")
    return result


def append_page(state,rows):
    if state["done"]:
        raise ValueError("Capture already completed")
    kind=state["kinds"][state["index"]]
    if any(r["kind"]!=kind for r in rows) or len(rows)>PAGE:
        raise ValueError("Unexpected entity page")
    keys={(r["kind"],r["id"]) for r in state["rows"]}
    for row in rows:
        key=(row["kind"],row["id"])
        if key in keys:
            raise ValueError("Duplicate identity across pages; restart capture")
        keys.add(key)
    state["rows"]+=rows
    if len(state["rows"])>MAX_ROWS or len(canonical(state["rows"]))>MAX_BYTES:
        raise ValueError("Online snapshot exceeds limits")
    if len(rows)<PAGE:
        state["index"]+=1
        state["start"]=1
        state["done"]=state["index"]==len(state["kinds"])
    else:
        state["start"]+=PAGE
    return state


def canonical(rows):
    return json.dumps(sorted(rows,key=lambda r:(r["kind"],r["id"])),ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()

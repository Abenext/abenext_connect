"""Bounded Invoice/Bill transport; production requires explicit authorized caller."""
import json
import re
import time
from decimal import Decimal
from . import online_protocol as q,online_ack

def wire(candidate):
    body=json.loads(json.dumps(candidate["body"]))
    entity=candidate["entity"]
    if entity not in ("Invoice","Bill"):raise ValueError("Unsupported entity")
    detail="SalesItemLineDetail" if entity=="Invoice" else "ItemBasedExpenseLineDetail"
    for row in body["Line"]:
        for target,key in ((row,"Amount"),(row[detail],"Qty"),(row[detail],"UnitPrice")):
            value=Decimal(target[key]);number=float(value)
            if not value.is_finite() or Decimal(str(number))!=value:raise ValueError("Numeric precision differs")
            target[key]=number
    return json.dumps(body,allow_nan=False,separators=(",",":")).encode()

def create(environment,realm,bearer,candidate,operation,*,production=False):
    if (environment != ("Production" if production is True else "Sandbox")
        or not re.fullmatch(r"[0-9a-f]{64}",operation)):
        raise ValueError("Explicit environment authorization required")
    raw=wire(candidate)
    import requests
    url=q.base(environment,realm)+"/"+candidate["entity"].lower()+"?requestid="+operation[:50]
    try:
        with requests.Session() as session:
            session.trust_env=False
            with session.post(url,data=raw,headers={"Authorization":"Bearer "+bearer,"Content-Type":"application/json","Accept":"application/json"},timeout=(4,6),allow_redirects=False,stream=True) as response:
                if response.status_code!=200:raise ValueError("Unconfirmed posting")
                chunks=[];size=0;deadline=time.monotonic()+10
                for chunk in response.iter_content(16384):
                    size+=len(chunk)
                    if size>q.MAX_BYTES or time.monotonic()>deadline:raise ValueError("Response exceeds bounds")
                    chunks.append(chunk)
                result=json.loads(b"".join(chunks))
                if not isinstance(result,dict) or result.get("Fault"):raise ValueError("Unconfirmed posting")
                return result
    except (requests.RequestException,ValueError,UnicodeError):
        raise ValueError("Posting outcome unknown") from None

def read_back(environment,realm,bearer,candidate,ack,*,production=False):
    entity=candidate["entity"]
    if environment!=("Production" if production is True else "Sandbox") or entity not in ("Invoice","Bill"):raise ValueError("Unsupported readback")
    identity=q.realm(ack[entity]["Id"])
    remote=q._json("GET",q.base(environment,realm)+"/"+entity.lower()+"/"+identity,bearer=bearer)
    return online_ack.verify(candidate,ack,remote)

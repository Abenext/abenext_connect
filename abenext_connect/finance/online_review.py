"""Online service Invoice/Bill candidate; exact provider identities only."""
import hashlib
import json
import re
from datetime import date
from decimal import Decimal
from urllib.parse import urlencode
from . import transaction_review as tx
from . import online_protocol as q
from abenext_connect.intelligence import draft_policy as drafts


def identity(value):
    return q.realm(value)


def _find(records,kind,selected):
    identity(selected)
    found=[r for r in records if r["kind"]==kind and r["id"]==selected and r["active"] is True]
    if len(found)!=1:
        raise ValueError("Select an exact active Online "+kind+" ID")
    return found[0]


def prepare(payload,configuration,source_digest,requester,records):
    clean=drafts.normalize_review(payload["kind"],payload["fields"],payload["rows"])
    kind,fields,rows=clean["kind"],clean["fields"],clean["rows"]
    if kind not in ("Sales Invoice","Vendor Bill"):
        raise ValueError("Only Online Invoice/Bill candidates supported")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./_-]{0,20}",fields["Reference"]):
        raise ValueError("Use an explicit document number of up to 21 safe characters")
    if fields["Tax"] not in ("","0","0.0","0.00"):
        raise ValueError("Taxed transactions require a tax-aware adapter")
    party=_find(records,"Customer" if kind=="Sales Invoice" else "Vendor",fields["Party"])
    lines=[]
    for row in rows:
        if row.get("QuickBooks Account"):
            _find(records,"Account",row["QuickBooks Account"])
            raise ValueError("Explicit account lines or overrides require a future account-aware adapter. Remove the account for service-item validation.")
        item=_find(records,"Item",row["QuickBooks Item/Account"])
        if item["type"]!="Service":
            raise ValueError("Only Service items supported")
        lines.append({"item_id":item["id"],"quantity":row["Quantity"],"rate":row["Rate"],"amount":row["Amount"]})
    review=tx.prepare(mapping=configuration,source_digest=source_digest,kind=kind,party_id=party["id"],
        reference=fields["Reference"],posting_date=fields["Date"],currency=fields["Currency"],lines=lines,
        total=fields["Total"],requested_by=requester)
    if fields["Subtotal"] and tx._money(fields["Subtotal"])!=Decimal(review.total):
        raise ValueError("Subtotal mismatch")
    due=fields["Due Date"]
    if due and (date.fromisoformat(due).isoformat()!=due or due<review.posting_date):
        raise ValueError("Invalid due date")
    invoice=kind=="Sales Invoice"
    detail="SalesItemLineDetail" if invoice else "ItemBasedExpenseLineDetail"
    # Decimal strings are deliberate in stored preview; a future dispatcher
    # must serialize JSON numbers losslessly and verify provider defaults.
    body={"CustomerRef" if invoice else "VendorRef":{"value":party["id"]},
        "DocNumber":review.reference,"TxnDate":review.posting_date,
        "CurrencyRef":{"value":review.currency},"Line":[
            {"DetailType":detail,"Amount":amount,detail:{"ItemRef":{"value":item},"Qty":qty,"UnitPrice":rate}}
            for item,qty,rate,amount in review.lines]}
    if due:body["DueDate"]=due
    return {"entity":"Invoice" if invoice else "Bill","body":body,
            "reference":review.reference,"party":party["id"],"total":review.total,"currency":review.currency,
            "transaction_digest":review.digest,"dispatch_enabled":False}


def duplicate_query(candidate):
    kind=candidate["entity"];ref=candidate["reference"]
    if kind not in ("Invoice","Bill") or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./_-]{0,20}",ref):
        raise ValueError("Invalid duplicate lookup")
    return "SELECT * FROM "+kind+" WHERE DocNumber = '"+ref+"' MAXRESULTS 100"


def duplicate_result(response,candidate):
    data=response.get("QueryResponse") if isinstance(response,dict) else None
    if not isinstance(data,dict):
        raise ValueError("Missing query response")
    rows=data.get(candidate["entity"],[])
    if (not isinstance(rows,list) or len(rows)>100 or set(data)-{candidate["entity"],"startPosition","maxResults","totalCount"}
            or type(data.get("totalCount",len(rows))) is not int or data.get("totalCount",len(rows))>len(rows)
            or (rows and data.get("startPosition",1)!=1)):
        raise ValueError("Unexpected or incomplete duplicate response")
    seen=set();matches=[]
    for row in rows:
        if not isinstance(row,dict) or not isinstance(row.get("DocNumber"),str) or row["DocNumber"].casefold()!=candidate["reference"].casefold():
            raise ValueError("Unexpected document number")
        rid=identity(row.get("Id"))
        if rid in seen:raise ValueError("Duplicate response identity")
        seen.add(rid)
        matches.append(rid)
    return {"outcome":"Possible duplicate" if matches else "No match reported","matches":matches,
            "posting_enabled":False,"complete_uniqueness_proof":False}


def check_duplicate(environment,realm,bearer,candidate):
    response=q._json("GET",q.base(environment,realm)+"/query?"+urlencode({"query":duplicate_query(candidate)}),bearer=bearer)
    return duplicate_result(response,candidate)

def transaction_evidence(response, candidate):
    """Identify existing documents and linked payment IDs, not new postings."""
    check = duplicate_result(response, candidate)
    rows = response["QueryResponse"].get(candidate["entity"], [])
    if len(rows) >= 100:
        raise ValueError("Online result limit reached; duplicate lookup incomplete")
    party_key = "CustomerRef" if candidate["entity"] == "Invoice" else "VendorRef"
    payment_types = ("Payment",) if candidate["entity"] == "Invoice" else ("BillPaymentCheck", "BillPaymentCreditCard", "BillPayment")
    details = []
    for row in rows:
        party = row.get(party_key) or {}
        if not isinstance(party, dict):
            raise ValueError("Invalid party reference")
        same_party = identity(party.get("value")) == candidate["party"]
        linked = row.get("LinkedTxn", [])
        if not isinstance(linked, list) or len(linked) > 200:
            raise ValueError("Invalid linked transaction evidence")
        payments = []
        for link in linked:
            if not isinstance(link, dict):
                raise ValueError("Invalid linked transaction")
            if link.get("TxnType") in payment_types:
                payment = {"type": link["TxnType"], "id": identity(link.get("TxnId"))}
                if payment not in payments:
                    payments.append(payment)
        when = row.get("TxnDate", "")
        if when and (not isinstance(when, str) or date.fromisoformat(when).isoformat() != when):
            raise ValueError("Invalid transaction date")
        currency_ref = row.get("CurrencyRef") or {}
        if not isinstance(currency_ref, dict):
            raise ValueError("Invalid currency reference")
        currency = currency_ref.get("value", "")
        total = ""
        if "TotalAmt" in row:
            total = str(tx._money(str(row["TotalAmt"])))
        details.append({"id": row["Id"], "same_party": same_party, "date": when, "total": total,
                        "currency": currency, "linked_payments": payments,
                        "exact_candidate": bool(same_party and when == candidate["body"]["TxnDate"]
                            and total == candidate["total"] and currency == candidate["currency"])})
    return {**check, "details": details}


def check_transaction(environment, realm, bearer, candidate):
    response = q._json("GET", q.base(environment, realm) + "/query?" + urlencode({"query": duplicate_query(candidate)}), bearer=bearer)
    return transaction_evidence(response, candidate)

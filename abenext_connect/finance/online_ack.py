"""Independent read-back validation for simple untaxed Online invoices/bills.

A matching acknowledgement alone is not proof of posting. Require exact
transaction ID, date, document number, party, currency and ordered lines.
No actual POST transport here.
"""
from decimal import Decimal, InvalidOperation
from .online_protocol import realm


def _amount(value):
    if isinstance(value,bool) or not isinstance(value,(str,int,float,Decimal)):
        raise ValueError("Invalid amount")
    try:v=Decimal(str(value))
    except InvalidOperation as exc:raise ValueError("Invalid amount") from exc
    if not v.is_finite():raise ValueError("Invalid amount")
    return v


def verify(candidate,acknowledgement,readback):
    entity=candidate["entity"]
    if entity not in ("Invoice","Bill"):raise ValueError("Unsupported transaction")
    if not isinstance(acknowledgement,dict) or not isinstance(readback,dict):
        raise ValueError("Missing provider evidence")
    ack=acknowledgement.get(entity);row=readback.get(entity)
    if not isinstance(ack,dict) or not isinstance(row,dict):raise ValueError("Missing transaction")
    rid=realm(ack.get("Id"))
    if row.get("Id")!=rid:raise ValueError("Transaction ID mismatch")
    expected=candidate["body"]
    party="CustomerRef" if entity=="Invoice" else "VendorRef"
    detail="SalesItemLineDetail" if entity=="Invoice" else "ItemBasedExpenseLineDetail"
    if (row.get("DocNumber")!=expected["DocNumber"] or row.get("TxnDate")!=expected["TxnDate"]
        or row.get(party,{}).get("value")!=expected[party]["value"]
        or row.get("CurrencyRef",{}).get("value")!=candidate["currency"]
        or _amount(row.get("TotalAmt"))!=_amount(candidate["total"])):
        raise ValueError("Transaction read-back differs")
    if expected.get("DueDate") and row.get("DueDate")!=expected["DueDate"]:
        raise ValueError("Due date differs")
    # Fail closed on unrecognized line types; permit only the generated
    # subtotal line in addition to explicitly expected service lines.
    lines=row.get("Line")
    if not isinstance(lines,list):raise ValueError("Missing lines")
    if any(x.get("DetailType") not in (detail,"SubTotalLineDetail") for x in lines):
        raise ValueError("Unexpected accounting line")
    actual=[x for x in lines if x.get("DetailType")==detail]
    if len(actual)!=len(expected["Line"]):raise ValueError("Line count differs")
    for a,b in zip(actual,expected["Line"]):
        x,y=a.get(detail,{}),b[detail]
        if (x.get("ItemRef",{}).get("value")!=y["ItemRef"]["value"]
            or any(_amount(x.get(k))!=_amount(y[k]) for k in ("Qty","UnitPrice"))
            or _amount(a.get("Amount"))!=_amount(b["Amount"])):
            raise ValueError("Service line read-back differs")
    tax=row.get("TxnTaxDetail",{}).get("TotalTax",0)
    if _amount(tax)!=0:raise ValueError("Unexpected provider tax")
    return {"id":rid,"sync_token":realm(row.get("SyncToken")),"verified":True}

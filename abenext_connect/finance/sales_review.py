"""Conservative sales-report checks. Never invent a report's net-sales basis.

Header/row sums are shown independently; discounts may be included in gross
or net, and taxes/refunds/settlement fees vary by source. Only explicitly
matching sums are described as matching, never as proof of settlement.
"""
from datetime import date
from decimal import Decimal
import re

FIELDS=("Gross Sales","Discounts","Tax","Refunds","Net Sales")
COLUMNS=("Gross Amount","Tax","Refund","Net Amount")


def amount(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{1,12}(?:\.[0-9]{1,2})?",value):
        raise ValueError("Enter explicit nonnegative decimal amounts, including zero")
    return Decimal(value).quantize(Decimal("0.01"))


def check(payload):
    kind=payload["kind"]
    if kind not in ("Daily Sales Report","POS Sales Summary","Merchant Settlement Report"):
        raise ValueError("Unsupported sales report")
    fields,rows=payload["fields"],payload["rows"]
    if not rows or not all(fields.get(k) for k in FIELDS):
        raise ValueError("Enter report totals and tender rows, including explicit zero amounts")
    if not re.fullmatch(r"[A-Z]{3}",fields["Currency"]):
        raise ValueError("Explicit three-letter currency required")
    report_date=date.fromisoformat(fields["Date"])
    if report_date.isoformat()!=fields["Date"]:
        raise ValueError("ISO report date required")
    totals={k:amount(fields[k]) for k in FIELDS}
    sums={k:Decimal("0.00") for k in COLUMNS}
    for row in rows:
        day=date.fromisoformat(row["Date"])
        if day.isoformat()!=row["Date"] or day!=report_date or not row["Payment Method"].strip():
            raise ValueError("Tender rows must match the explicit report date and name a payment method")
        for key in COLUMNS:
            sums[key]+=amount(row[key])
    comparisons={}
    for header,column in (("Gross Sales","Gross Amount"),("Tax","Tax"),("Refunds","Refund"),("Net Sales","Net Amount")):
        delta=sums[column]-totals[header]
        comparisons[header]={"reported":str(totals[header]),"row_sum":str(sums[column]),"difference":str(delta),"matches":delta==0}
    return {"currency":fields["Currency"],"date":fields["Date"],"rows":len(rows),
            "comparisons":comparisons,"all_compared_totals_match":all(x["matches"] for x in comparisons.values()),
            "discounts":str(totals["Discounts"]),"settlement_verified":False,"posting_enabled":False}

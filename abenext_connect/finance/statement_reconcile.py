"""Conservative bank/card statement reconciliation against user-supplied register.

Amounts are exact decimals. Register evidence is NOT authenticated provider data.
No automatic matching confirmation, deletion, creation or posting.
"""
import csv
import io
import re
from collections import Counter
from datetime import date
from decimal import Decimal
from abenext_connect.intelligence.draft_policy import normalize_review

KINDS=("Bank Statement","Credit Card Statement")
REGISTER_COLUMNS=("TxnID","AccountListID","Date","Currency","Reference","Amount")
EXTENDED_REGISTER_COLUMNS=REGISTER_COLUMNS+("Description","CounterAccountListID")
MAX_REGISTER=2000
MAX_CSV=512*1024
ZERO=Decimal("0.00")


def money(value, *, signed=False, optional=False):
    if optional and value=="":
        return ZERO
    if not isinstance(value,str) or not re.fullmatch(r"-?\d{1,12}(?:\.\d{1,2})?",value):
        raise ValueError("Use exact decimal amounts, without currency symbols or commas.")
    result=Decimal(value).quantize(Decimal("0.01"))
    if not signed and result<ZERO:
        raise ValueError("Movement columns must be nonnegative.")
    return result


def iso(value):
    if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
        raise ValueError("Use YYYY-MM-DD dates.")
    return value


def statement(payload):
    clean=normalize_review(payload["kind"],payload["fields"],payload["rows"])
    kind,fields,rows=clean["kind"],clean["fields"],clean["rows"]
    if kind not in KINDS:
        raise ValueError("Select a bank or credit card statement.")
    start,end=iso(fields["Period Start"]),iso(fields["Period End"])
    if start>end or not re.fullmatch(r"[A-Z]{3}",fields["Currency"]):
        raise ValueError("Invalid period or currency.")
    if not fields["Institution"] or not re.fullmatch(r"\d{4}",fields["Account Last Four"]):
        raise ValueError("Institution and account last four digits required.")
    opening,closing=money(fields["Opening Balance"],signed=True),money(fields["Closing Balance"],signed=True)
    if not rows:
        raise ValueError("At least one statement row required.")
    bank=kind=="Bank Statement"
    plus,minus=ZERO,ZERO
    running=opening
    previous=start
    # Section-wise statements group credits and debits separately. Opening/
    # closing arithmetic is order independent unless running balances exist.
    ordered=bank and any(row["Balance"] for row in rows)
    movements=[]
    running_issues=[]
    for index,row in enumerate(rows,1):
        when=iso(row["Date"])
        if not start<=when<=end or not row["Description"]:
            raise ValueError("Rows must have descriptions and dates within the statement period.")
        if ordered and when<previous:
            raise ValueError("Rows with running balances must be chronological.")
        previous=when
        incoming=money(row["Deposit" if bank else "Charge"],optional=True)
        outgoing=money(row["Withdrawal" if bank else "Credit/Payment"],optional=True)
        if (incoming>ZERO)==(outgoing>ZERO):
            raise ValueError("Row "+str(index)+": exactly one movement column must be positive.")
        amount=incoming-outgoing
        plus+=incoming
        minus+=outgoing
        running+=amount
        if bank and row["Balance"] and money(row["Balance"],signed=True)!=running:
            running_issues.append(index)
        movements.append({"row":index,"date":when,"reference":row["Reference"],
                          "description":row["Description"],"amount":str(amount)})
    delta=closing-running
    return {"kind":kind,"currency":fields["Currency"],"period_start":start,"period_end":end,
            "opening":str(opening),"closing":str(closing),"increases":str(plus),
            "decreases":str(minus),"calculated_closing":str(running),
            "difference":str(delta),"running_balance_issues":running_issues,
            "balanced":delta==ZERO and not running_issues,"movements":movements,
            "sign_convention":"Bank asset balance: deposits positive; withdrawals negative" if bank else
                "Card liability balance: charges positive; payments/credits negative"}


def parse_register(text, account, currency, provider="Desktop"):
    if not isinstance(text,str) or not text.strip() or len(text.encode("utf-8"))>MAX_CSV or "\x00" in text:
        raise ValueError("Register CSV must be 1–512 KiB.")
    pattern = r"[0-9]{1,30}" if provider == "Online" else r"[A-Za-z0-9-]{5,90}"
    if provider not in ("Online", "Desktop") or not isinstance(account, str) or not re.fullmatch(pattern,account):
        raise ValueError("Exact provider account ID required.")
    try:
        reader=csv.reader(io.StringIO(text.lstrip("\ufeff")),strict=True)
        header=tuple(next(reader,[]))
        if header not in (REGISTER_COLUMNS,EXTENDED_REGISTER_COLUMNS):
            raise ValueError("Register CSV header does not match a supported template.")
        rows,seen=[],set()
        for cells in reader:
            if not cells:
                continue
            if len(cells)!=len(header) or len(rows)>=MAX_REGISTER:
                raise ValueError("Invalid or oversized register CSV.")
            txn,acct,when,ccy,reference,amount=cells[:6]
            if (not re.fullmatch(pattern,txn) or txn in seen
                    or acct!=account or ccy!=currency or len(reference)>140
                    or any(ord(ch)<32 or ord(ch)==127 for ch in reference)):
                raise ValueError("Duplicate transaction ID or wrong account/currency.")
            seen.add(txn)
            amount=money(amount,signed=True)
            if not amount:
                raise ValueError("Zero register movement unsupported.")
            row={"txn_id":txn,"date":iso(when),"reference":reference,"amount":str(amount)}
            if header==EXTENDED_REGISTER_COLUMNS:
                description,counter=cells[6:]
                if len(description)>256 or any(ord(ch)<32 or ord(ch)==127 for ch in description) or (counter and (not re.fullmatch(pattern,counter) or counter==account)):
                    raise ValueError("Invalid description or counter-account ID.")
                row.update({"description":description,"counter_account":counter})
            rows.append(row)
        if not rows:
            raise ValueError("Register has no transactions.")
        return rows
    except csv.Error as exc:
        raise ValueError("Invalid CSV.") from exc


def compare(summary, register, counter_accounts=None, *, counter_basis="User-supplied register; unique reference/date/amount"):
    """Exact date/amount/reference candidates; never auto-confirm a match.

    Preserve repeated identical statement rows and detect competition for
    the same register transaction. A missing reference needs human review.
    """
    result=[]
    all_candidates=[]
    for row in summary["movements"]:
        matches=[r for r in register if r["date"]==row["date"] and r["amount"]==row["amount"]]
        ref=row["reference"].strip().casefold()
        exact=[r for r in matches if ref and r["reference"].strip().casefold()==ref]
        # Legacy register comparisons may omit the optional description.
        # Missing text cannot establish a description match.
        desc=" ".join((row.get("description") or "").casefold().split())
        # A description match never overrides two conflicting printed references.
        described=[r for r in matches if desc and desc==" ".join((r.get("description") or "").casefold().split())
                   and not (ref and r["reference"].strip() and r["reference"].strip().casefold()!=ref)]
        candidates=exact or described or matches
        status=("Unique reference candidate" if len(exact)==1 else "Ambiguous" if len(candidates)>1
                else "Unique description candidate" if described else "Reference mismatch candidate" if candidates and ref and candidates[0]["reference"].strip()
                else "Date/amount candidate" if candidates else "No candidate")
        all_candidates.append([r["txn_id"] for r in candidates])
        entry={**row,"status":status,"candidate_ids":[r["txn_id"] for r in candidates[:25]],
               "candidate_count":len(candidates)}
        if status=="Unique reference candidate" and counter_accounts:
            counter=candidates[0].get("counter_account")
            if counter in counter_accounts:
                entry["counter_account_candidate"]={"id":counter,"name":counter_accounts[counter],"basis":counter_basis}
        result.append(entry)
    usage=Counter(txn for ids in all_candidates for txn in ids)
    for row, ids in zip(result, all_candidates):
        if any(usage[txn]>1 for txn in ids):
            row["status"]="Competing candidate"
            row.pop("counter_account_candidate",None)
    represented={txn for row in result for txn in row["candidate_ids"]}
    # If candidate list was truncated, unrepresented is only a lower-confidence
    # comparison, not an assertion that the ledger transaction is missing.
    return {"rows":result,"counts":dict(Counter(r["status"] for r in result)),
            "register_count":len(register),
            "register_without_displayed_candidate":sum(r["txn_id"] not in represented for r in register
                if summary["period_start"]<=r["date"]<=summary["period_end"]),
            "provider_verified":False,"posting_enabled":False}

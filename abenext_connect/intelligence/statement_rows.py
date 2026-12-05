"""Conservative table candidates from layout-preserving extracted text.

Only explicit column headers and unambiguous ISO dates/decimal values.
No inferred debit/credit direction, no deduplication of legitimate equal rows.
All candidates require review against original; not a full statement parser.
"""
from datetime import date
from decimal import Decimal
import re

from .document_types import CATALOG, INVOICE_KINDS, _layout_cells

ALIASES = {
    "Date": ("date", "transaction date"),
    "Description": ("description", "details", "transaction description", "merchant"),
    "Reference": ("reference", "ref", "reference number"),
    "Withdrawal": ("withdrawal", "withdrawals", "debit", "debits"),
    "Deposit": ("deposit", "deposits", "credit", "credits"),
    "Balance": ("balance", "running balance"),
    "Charge": ("charge", "charges", "purchases"),
    "Credit/Payment": ("credit/payment", "credits/payments", "payments/credits", "credit", "payments"),
    "Quantity": ("quantity", "qty"),
    "Rate": ("rate", "unit price"),
    "Amount": ("amount", "line total"),
    "Payment Method": ("payment method", "tender type", "tender"),
    "Gross Amount": ("gross amount", "gross sales"),
    "Tax": ("tax", "sales tax"),
    "Refund": ("refund", "refunds"),
    "Net Amount": ("net amount", "net sales"),
}
SUPPORTED = {
    "Bank Statement": ("Date", "Description", "Withdrawal", "Deposit"),
    "Credit Card Statement": ("Date", "Description", "Charge", "Credit/Payment"),
    "Sales Invoice": ("Description", "Quantity", "Rate", "Amount"),
    "Vendor Bill": ("Description", "Quantity", "Rate", "Amount"),
    "Invoice (direction unverified)": ("Description", "Quantity", "Rate", "Amount"),
    "Sales Receipt": ("Description", "Quantity", "Rate", "Amount"),
    "Utility Bill": ("Description", "Quantity", "Rate", "Amount"),
    "Daily Sales Report": ("Date", "Payment Method", "Gross Amount", "Tax", "Refund", "Net Amount"),
    "POS Sales Summary": ("Date", "Payment Method", "Gross Amount", "Tax", "Refund", "Net Amount"),
    "Merchant Settlement Report": ("Date", "Payment Method", "Gross Amount", "Tax", "Refund", "Net Amount"),
}
NUMBERS = {"Withdrawal", "Deposit", "Balance", "Charge", "Credit/Payment", "Quantity", "Rate", "Amount", "Gross Amount", "Tax", "Refund", "Net Amount"}


def _split(line):
    # Explicit pipes/tabs preserve empty columns. Space layout cannot
    # preserve omitted middle cells, so unmatched column counts are skipped.
    if "|" in line:
        return [x.strip() for x in line.split("|")]
    if "\t" in line:
        return [x.strip() for x in line.split("\t")]
    return re.split(r" {2,}", line.strip())


INVOICE_HEADERS = {"Description": ("item description", "product description", "service description", "item", "product", "service", "services", "particulars", "item / description", "product / service", "product/service", "item/service"),
                   "Quantity": ("qty.", "units", "hours"),
                   "Rate": ("unit cost", "price", "unit rate", "price per unit"),
                   "Amount": ("line amount", "extended price", "extended amount", "total price", "total", "net amount")}


def _header(cells, allowed, kind=None):
    result = []
    for cell in cells:
        name = " ".join(cell.casefold().split())
        matches = [field for field in allowed if name in ALIASES.get(field, ()) or (kind in INVOICE_KINDS and name in INVOICE_HEADERS.get(field, ()))]
        if len(matches) != 1:
            return None
        result.append(matches[0])
    return result if len(result) == len(set(result)) else None


def _number(value, field, kind):
    if kind in INVOICE_KINDS and field in ("Rate", "Amount"):
        # Currency-marked invoice values are amounts, not a currency guess.
        value = re.sub(r"^(?:USD|CAD|AUD|NZD|GBP|EUR|PKR|US\$|CA\$|C\$|A\$|\$|£|€)[ \t]*", "", value)
    if value in ("", "-", "—"):
        return ""
    if not re.fullmatch(r"-?(?:\d{1,12}|\d{1,3}(?:,\d{3}){1,3})(?:\.\d{1,2})?", value):
        raise ValueError("Ambiguous numeric cell")
    number = Decimal(value.replace(",", ""))
    if field != "Balance" and number < 0:
        raise ValueError("Negative amount needs manual interpretation")
    return str(number.quantize(Decimal("0.01")))


def _row(cells, header, kind):
    columns = CATALOG[kind][1]
    row = dict.fromkeys(columns, "")
    for field, value in zip(header, cells):
        if len(value) > 256 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("Invalid cell")
        if field == "Date":
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError("Ambiguous date")
        if field in NUMBERS:
            value = _number(value, field, kind)
        row[field] = value
    if kind in ("Daily Sales Report","POS Sales Summary","Merchant Settlement Report"):
        if not row["Payment Method"] or re.match(r"(?i)^(?:sub\s*total|total|grand total)\b",row["Payment Method"]):
            raise ValueError("Summary or missing tender")
        if any(not row[k] for k in ("Gross Amount","Tax","Refund","Net Amount")):
            raise ValueError("Explicit tender amounts required; no assumed zero")
        # Preserve explicitly labelled amounts even when tax or fees change
        # their relationship. A separate reviewer checks the report basis.
        return row
    if not row["Description"] or re.match(r"(?i)^(?:sub\s*total|total|balance forward|opening balance|closing balance)\b", row["Description"]):
        raise ValueError("Summary rather than transaction")
    if kind == "Bank Statement":
        a,b = row["Withdrawal"],row["Deposit"]
        if bool(a and Decimal(a)) == bool(b and Decimal(b)):
            raise ValueError("Unclear bank direction")
    elif kind == "Credit Card Statement":
        a,b = row["Charge"],row["Credit/Payment"]
        if bool(a and Decimal(a)) == bool(b and Decimal(b)):
            raise ValueError("Unclear card direction")
    else:
        # Accept explicitly printed description/amount rows even if the
        # source table does not have quantity or rate columns. Never invent them.
        if not row["Amount"] or any(not row[k] for k in ("Quantity", "Rate") if k in header):
            raise ValueError("Incomplete invoice row")
        if row["Quantity"] and row["Rate"] and Decimal(row["Quantity"]) * Decimal(row["Rate"]) != Decimal(row["Amount"]):
            raise ValueError("Line amount mismatch")
    return row


def suggest_rows(text, kind):
    if kind not in SUPPORTED:
        return {"rows": [], "skipped": 0, "header_found": False}
    required = {"Description", "Amount"} if kind in INVOICE_KINDS else set(SUPPORTED[kind])
    allowed = set(CATALOG[kind][1]) & set(ALIASES)
    header = None
    found = False
    rows, skipped = [], 0
    description_start = None
    for line in text.replace("\f","\n\f\n").split("\n"):
        # Page/form-feed boundaries must not carry a prior page header into
        # an unrelated table. Require a repeated header after page breaks.
        if "\f" in line:
            header = None
            description_start = None
            line=line.rsplit("\f",1)[-1]
        if not line.strip():
            description_start = None
            continue
        cells = _split(line)
        candidate = _header(cells, allowed, kind)
        if candidate and required <= set(candidate):
            header = candidate
            description_start = None
            found = True
            continue
        if not header:
            continue
        if kind in INVOICE_KINDS and re.match(r"(?i)^\s*(?:sub[ -]?total|grand total|invoice total|total(?: amount| due)?|sales tax|tax|vat|gst|amount due|balance due|payment terms)(?:\s|:|$)", line):
            header = None
            description_start = None
            continue
        if len(cells) != len(header):
            # Fixed-width invoice descriptions can wrap on the next line.
            # Only join immediately adjacent, aligned text; never totals.
            if kind in INVOICE_KINDS and description_start is not None and len(cells) == 1:
                aligned = _layout_cells(line)
                tail = cells[0]
                if (len(aligned) == 1 and abs(aligned[0][0] - description_start) <= 3
                        and any(c.isalpha() for c in tail)
                        and not re.match(r"(?i)^(?:sub[ -]?total|sales tax|tax|vat|gst|total|amount due|balance due|payment|notes?|terms|page)\b", tail)
                        and len(rows[-1]["Description"] + " " + tail) <= 256
                        and all(ord(c) >= 32 and ord(c) != 127 for c in tail)):
                    rows[-1]["Description"] += " " + tail
                    continue
            description_start = None
            if len(cells) > 1:
                skipped += 1
            continue
        try:
            row = _row(cells, header, kind)
        except (ValueError, ArithmeticError):
            description_start = None
            skipped += 1
            continue
        if len(rows) >= 200:
            description_start = None
            skipped += 1
            continue
        rows.append(row)
        description_start = None
        if kind in INVOICE_KINDS and "|" not in line and "\t" not in line:
            positions = _layout_cells(line)
            if len(positions) == len(header):
                description_start = positions[header.index("Description")][0]
    return {"rows": rows, "skipped": skipped, "header_found": found}

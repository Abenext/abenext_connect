"""Conservative table candidates from layout-preserving extracted text.

Only explicit column headers and unambiguous ISO dates/decimal values.
No inferred debit/credit direction, no deduplication of legitimate equal rows.
All candidates require review against original; not a full statement parser.
"""
from datetime import date
from decimal import Decimal
import re

from .document_types import CATALOG, INVOICE_KINDS, _layout_cells, statement_period, statement_date, review_fields

ALIASES = {
    "Date": ("date", "transaction date", "posting date", "value date", "txn date"),
    "Description": ("description", "details", "transaction description", "merchant", "transaction details", "particulars", "narration", "transaction type and details"),
    "Reference": ("reference", "ref", "reference number"),
    "Withdrawal": ("withdrawal", "withdrawals", "withdraws", "withdrawal amount", "debit", "debits", "debit amount", "money out", "paid out"),
    "Deposit": ("deposit", "deposits", "deposit amount", "credit", "credits", "credit amount", "money in", "paid in"),
    "Balance": ("balance", "running balance"),
    "Charge": ("charge", "charges", "purchases"),
    "Credit/Payment": ("credit/payment", "credits/payments", "payments/credits", "payments and credits", "payments and other credits", "credit", "payments"),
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
    "Loan Statement": ("Date", "Description", "Withdrawal", "Deposit"),
    "Credit Card Statement": ("Date", "Description", "Charge", "Credit/Payment"),
    "Sales Invoice": ("Description", "Quantity", "Rate", "Amount"),
    "Vendor Bill": ("Description", "Quantity", "Rate", "Amount"),
    "Invoice (direction unverified)": ("Description", "Quantity", "Rate", "Amount"),
    "Sales Receipt": ("Description", "Quantity", "Rate", "Amount"),
    "Utility Bill": ("Description", "Quantity", "Rate", "Amount"),
    "Expense Receipt": ("Description", "Amount"),
    "Payment Voucher": ("Description", "Amount"),
    "Cheque": ("Description", "Amount"),
    "Deposit Slip": ("Description", "Amount"),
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
    if field != "Quantity":
        # Currency-marked invoice values are amounts, not a currency guess.
        value = re.sub(r"^(?:USD|CAD|AUD|NZD|GBP|EUR|PKR|US\$|CA\$|C\$|A\$|\$|£|€)[ \t]*", "", value)
    if value in ("", "-", "—"):
        return ""
    places = 6 if field in ("Quantity", "Rate") else 2
    if not re.fullmatch(r"-?(?:\d{1,12}|\d{1,3}(?:,\d{3}){1,3})(?:\.\d{1,"+str(places)+r"})?", value):
        raise ValueError("Ambiguous numeric cell")
    number = Decimal(value.replace(",", ""))
    if field != "Balance" and number < 0:
        raise ValueError("Negative amount needs manual interpretation")
    return format(number, "f") if field in ("Quantity", "Rate") and number.as_tuple().exponent < -2 else str(number.quantize(Decimal("0.01")))


def _row(cells, header, kind, period=None):
    columns = CATALOG[kind][1]
    row = dict.fromkeys(columns, "")
    for field, value in zip(header, cells):
        if len(value) > 256 or any(ord(c) < 32 or ord(c) == 127 for c in value):
            raise ValueError("Invalid cell")
        if field == "Date":
            value = statement_date(value, period)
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
    if not row["Description"] or re.match(r"(?i)^(?:sub\s*total|total|balance forward|opening balance|closing balance|previous balance|ending balance|beginning balance)\b", row["Description"]):
        raise ValueError("Summary rather than transaction")
    if kind in ("Bank Statement", "Loan Statement"):
        a,b = row["Withdrawal"],row["Deposit"]
        if bool(a and Decimal(a)) == bool(b and Decimal(b)):
            raise ValueError("Unclear bank direction")
    elif kind in ("Expense Receipt", "Payment Voucher", "Cheque", "Deposit Slip"):
        if not row["Amount"] or Decimal(row["Amount"]) <= 0:
            raise ValueError("Missing payment amount")
    elif kind == "Credit Card Statement":
        a,b = row["Charge"],row["Credit/Payment"]
        if bool(a and Decimal(a)) == bool(b and Decimal(b)):
            raise ValueError("Unclear card direction")
    else:
        # Accept explicitly printed description/amount rows even if the
        # source table does not have quantity or rate columns. Never invent them.
        if not row["Amount"] or any(not row[k] for k in ("Quantity", "Rate") if k in header):
            raise ValueError("Incomplete invoice row")
        if row["Quantity"] and row["Rate"] and (Decimal(row["Quantity"]) * Decimal(row["Rate"])).quantize(Decimal("0.01")) != Decimal(row["Amount"]):
            raise ValueError("Line amount mismatch")
    return row


def _sparse_bank(line, header, positions, previous):
    """Recover an omitted debit/credit cell only with unique balance evidence.

    Require a fixed-width bank table with explicit debit, credit and balance
    columns. A row must have exactly one movement and one running balance;
    an optional reference must occupy its own printed column.
    """
    if previous is None or "Balance" not in header or "|" in line or "\t" in line:
        return None
    if header[:2] != ["Date", "Description"] or header[-1] != "Balance":
        return None
    if set(header[2:-1]) not in ({"Withdrawal", "Deposit"}, {"Reference", "Withdrawal", "Deposit"}):
        return None
    cells = _layout_cells(line)
    if len(cells) not in (4, 5):
        return None
    values = [value for _, value in cells]
    if len(cells) == 5 and "Reference" not in header:
        return None
    try:
        movement = Decimal(_number(values[-2], "Deposit", "Bank Statement"))
        balance = Decimal(_number(values[-1], "Balance", "Bank Statement"))
    except (ValueError, ArithmeticError):
        return None
    if movement <= 0:
        return None
    direction = "Deposit" if previous + movement == balance else "Withdrawal" if previous - movement == balance else None
    if direction is None:
        return None
    # Printed positions must also support the calculated direction. Never
    # assign an amount that is visibly in the other movement column.
    def closest_numeric(cell):
        start, value = cell
        center = start + len(value)/2
        ranked = sorted((abs(center - (positions[header.index(k)][0] + len(positions[header.index(k)][1])/2)), k)
                        for k in ("Withdrawal", "Deposit", "Balance"))
        return ranked[0][1] if ranked[0][0]+2 < ranked[1][0] else None
    if closest_numeric(cells[-2]) != direction or closest_numeric(cells[-1]) != "Balance":
        return None
    result = dict.fromkeys(header, "")
    result.update({"Date":values[0], "Description":values[1], direction:values[-2], "Balance":values[-1]})
    if len(cells) == 5:
        result["Reference"] = values[2]
    return [result[key] for key in header]


# Explicit section headings, not guessed transaction descriptions.
SECTION_DIRECTIONS = {
    "deposits and other credits": "Deposit",
    "withdrawals and other debits": "Withdrawal",
    "service fees": "Withdrawal",
    "checks": "Withdrawal",
}
SECTION_COLUMNS = ["Date", "Description", "Amount"]


def _section_title(line):
    label = " ".join(line.casefold().split())
    return re.sub(r"\s+(?:\(?continued\)?|-\s*continued)$", "", label)


def _section_bank_row(cells, direction, period):
    # Poppler may split a description ending in an embedded original
    # transaction date into a separate cell. It is description evidence,
    # not a new posting date or another amount. Only accept that shape.
    if (len(cells) == 4 and cells[1].endswith("-")
            and re.fullmatch(r"\d{1,2}/\d{1,2}/\d{4}", cells[2])):
        from .document_types import numeric_date
        numeric_date(cells[2], "mdy")
        cells = [cells[0], cells[1] + " " + cells[2], cells[3]]
    if len(cells) != 3:
        raise ValueError("Incomplete section transaction")
    # This signed statement layout prints negative debits and positive
    # credits. Contradictory signs are review exceptions, not corrections.
    value = Decimal(_number(cells[2], "Balance", "Bank Statement"))
    if not value or (direction == "Deposit") != (value > 0):
        raise ValueError("Amount conflicts with signed statement section")
    amount = str(abs(value))
    return _row([cells[0], cells[1], amount], ["Date", "Description", direction],
                "Bank Statement", period)


def suggest_rows(text, kind):
    if kind not in SUPPORTED:
        return {"rows": [], "skipped": 0, "header_found": False}
    required = {"Description", "Amount"} if kind in INVOICE_KINDS else set(SUPPORTED[kind])
    allowed = set(CATALOG[kind][1]) & set(ALIASES)
    header = None
    found = False
    rows, skipped = [], 0
    description_start = None
    bank = kind in ("Bank Statement", "Loan Statement")
    period = statement_period(text) if bank or kind == "Credit Card Statement" else None
    opening = review_fields(text, kind).get("Opening Balance") if bank else None
    previous = Decimal(opening) if opening else None
    positions = []
    section = None
    section_table = False
    for line in text.replace("\f","\n\f\n").split("\n"):
        # Page/form-feed boundaries must not carry a prior page header into
        # an unrelated table. Require a repeated header after page breaks.
        if "\f" in line:
            header = None
            section = None
            section_table = False
            description_start = None
            line=line.rsplit("\f",1)[-1]
        if not line.strip():
            description_start = None
            continue
        cells = _split(line)
        if kind == "Bank Statement":
            title = _section_title(line)
            if title in SECTION_DIRECTIONS:
                section = SECTION_DIRECTIONS[title]
                section_table = False
                header = None
                previous = None
                continue
            if (title.startswith(("daily ledger balances", "daily ending balances",
                                  "daily balances", "account summary", "total "))
                    or title == "balance summary"):
                section = None
                section_table = False
                header = None
                previous = None
                continue
            if section and _header(cells, set(SECTION_COLUMNS)) == SECTION_COLUMNS:
                section_table = True
                found = True
                header = None
                continue
            if section_table:
                # A dated row must be complete and explicitly signed.
                # Narrative, continuation notes and ledger summaries are
                # never treated as amounts or fabricated transactions.
                if re.match(r"^\d{1,4}[/-]\d{1,2}(?:[/-]\d{2,4})?\b", cells[0]):
                    try:
                        row = _section_bank_row(cells, section, period)
                        if len(rows) >= 200:
                            raise ValueError("Review row limit")
                        rows.append(row)
                    except (ValueError, ArithmeticError):
                        skipped += 1
                    continue
                if not _header(cells, allowed, kind):
                    continue
                section = None
                section_table = False
        candidate = _header(cells, allowed, kind)
        if candidate and required <= set(candidate):
            header = candidate
            positions = _layout_cells(line)
            description_start = None
            found = True
            continue
        if not header:
            continue
        if kind in INVOICE_KINDS and re.match(r"(?i)^\s*(?:sub[ -]?total|grand total|invoice total|total(?: amount| due)?|sales tax|tax|vat|gst|amount due|balance due|payment terms)(?:\s|:|$)", line):
            header = None
            description_start = None
            continue
        if bank and len(cells) >= 3 and re.fullmatch(r"(?i)(?:previous|opening|beginning) balance", cells[1]):
            try:
                previous = Decimal(_number(cells[-1], "Balance", kind))
            except (ValueError, ArithmeticError):
                previous = None
            continue
        if bank and len(cells) != len(header) and len(positions) == len(header):
            recovered = _sparse_bank(line, header, positions, previous)
            if recovered is not None:
                cells = recovered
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
                if bank: previous = None
            continue
        try:
            row = _row(cells, header, kind, period)
            # Explicit bank columns are evidence of direction, not proof of
            # amount accuracy. Reject a conflicting running balance when a
            # preceding balance is available; never silently correct it.
            if bank and previous is not None and row["Balance"]:
                expected = previous + Decimal(row["Deposit"] or "0") - Decimal(row["Withdrawal"] or "0")
                if expected != Decimal(row["Balance"]):
                    raise ValueError("Running balance mismatch")
        except (ValueError, ArithmeticError):
            description_start = None
            if bank: previous = None
            skipped += 1
            continue
        if len(rows) >= 200:
            description_start = None
            skipped += 1
            continue
        rows.append(row)
        if bank:
            previous = Decimal(row["Balance"]) if row["Balance"] else None
        description_start = None
        if kind in INVOICE_KINDS and "|" not in line and "\t" not in line:
            positions = _layout_cells(line)
            if len(positions) == len(header):
                description_start = positions[header.index("Description")][0]
    return {"rows": rows, "skipped": skipped, "header_found": found}

"""Provider-neutral review schemas. Candidate routes are not posting commands."""
from decimal import Decimal, InvalidOperation
from datetime import date
import re

INVOICE = ("Reference", "Date", "Due Date", "Party", "Currency", "Subtotal", "Tax", "Total")
LINES = ("Description", "Quantity", "Rate", "Amount", "QuickBooks Item/Account", "QuickBooks Account")
STATEMENT = ("Institution", "Account Last Four", "Period Start", "Period End", "Currency", "Opening Balance", "Closing Balance")
BANK_ROWS = ("Date", "Description", "Reference", "Withdrawal", "Deposit", "Balance", "QuickBooks Account", "Match Status")
CARD_ROWS = ("Date", "Description", "Reference", "Charge", "Credit/Payment", "QuickBooks Account", "Match Status")
SALES = ("Reference", "Date", "Currency", "Gross Sales", "Discounts", "Tax", "Refunds", "Net Sales")
SALES_ROWS = ("Date", "Payment Method", "Gross Amount", "Tax", "Refund", "Net Amount", "QuickBooks Account")
PAYMENT = ("Reference", "Date", "Party", "Currency", "Total", "Payment Method", "QuickBooks Account")
PAYMENT_ROWS = ("Description", "Amount", "QuickBooks Account", "Linked Transaction")
REPORT = ("Period Start", "Period End", "Currency", "Company")
REPORT_ROWS = ("Account", "Description", "Debit", "Credit", "Balance")
CATALOG = {
    "Bank Statement": (STATEMENT, BANK_ROWS, "Reconcile existing transactions first; review unmatched deposits, checks, transfers and payments."),
    "Credit Card Statement": (STATEMENT, CARD_ROWS, "Reconcile existing charges, credits and card payments; never treat every row as an expense."),
    "Sales Invoice": (INVOICE, LINES, "Invoice"),
    "Vendor Bill": (INVOICE, LINES, "Bill"),
    "Invoice (direction unverified)": (INVOICE, LINES, "Confirm seller/buyer against the selected company before choosing Invoice or Bill."),
    "Daily Sales Report": (SALES, SALES_ROWS, "SalesReceipt or Invoice candidates; reconcile settlements and existing sales."),
    "POS Sales Summary": (SALES, SALES_ROWS, "SalesReceipt or Invoice candidates; avoid duplicating summarized sales."),
    "Sales Receipt": (INVOICE, LINES, "SalesReceipt"),
    "Expense Receipt": (PAYMENT, PAYMENT_ROWS, "Check, CreditCardCharge or Purchase candidate depending on payment and provider."),
    "Credit Note": (INVOICE, LINES, "Confirm direction: CreditMemo or VendorCredit."),
    "Debit Note": (INVOICE, LINES, "Adjustment review; no automatic transaction type."),
    "Utility Bill": (INVOICE, LINES, "Bill or expense candidate; verify existing payment."),
    "Cheque": (PAYMENT, PAYMENT_ROWS, "Check or linked payment candidate; verify cleared transaction."),
    "Payment Voucher": (PAYMENT, PAYMENT_ROWS, "Match invoice or bill before payment."),
    "Deposit Slip": (PAYMENT, PAYMENT_ROWS, "Deposit candidate; match underlying receipts."),
    "Payroll Summary": (REPORT, REPORT_ROWS, "Payroll review only; no automatic posting."),
    "Loan Statement": (STATEMENT, BANK_ROWS, "Reconcile principal, interest and fees; verify account mapping."),
    "Merchant Settlement Report": (SALES, SALES_ROWS, "Reconcile gross sales, fees, refunds and net bank settlement."),
    "Tax Documents": (REPORT, REPORT_ROWS, "Review only."),
    "General Ledger": (REPORT, REPORT_ROWS, "Read-only comparison; no automatic journal entries."),
    "Trial Balance": (REPORT, REPORT_ROWS, "Read-only comparison."),
    "Profit & Loss": (REPORT, REPORT_ROWS, "Read-only comparison."),
    "Balance Sheet": (REPORT, REPORT_ROWS, "Read-only comparison."),
    "Other Documents": (("Reference", "Date", "Description"), ("Description", "Value"), "Manual review only."),
}


def catalog():
    return {kind: {"fields": list(fields), "columns": list(columns), "quickbooks_review": route}
            for kind, (fields, columns, route) in CATALOG.items()}


def suggested_type(classification):
    kind = classification.get("document_type")
    if kind in CATALOG:
        return kind
    category = classification.get("category", "")
    reason = classification.get("reason", "")
    if category in ("Personal Tax Returns", "Business Tax Returns"):
        return "Tax Documents"
    if category == "Payroll":
        return "Payroll Summary"
    if reason == "Invoice direction needs review":
        return "Invoice (direction unverified)"
    if reason == "POS sales summary; review required":
        return "POS Sales Summary"
    if reason == "Merchant settlement; review required":
        return "Merchant Settlement Report"
    if reason.startswith("Daily sales summary"):
        return "Daily Sales Report"
    return "Other Documents"


# Only exact, explicitly labelled values. Ambiguous or conflicting values
# remain blank. No inferred currency, party direction or statement balances.
ALIASES = {
    "Reference": ("invoice number", "invoice no", "bill number", "bill no", "reference", "report reference", "receipt number", "receipt no", "cheque no", "check no", "cheque number", "check number", "transaction id", "voucher no", "deposit reference"),
    "Institution": ("institution", "bank name", "card issuer", "financial institution"),
    "Account Last Four": ("account last four", "last four digits", "card last four"),
    "Date": ("invoice date", "bill date", "date", "report date", "sales date", "receipt date", "payment date", "deposit date", "cheque date", "check date"),
    "Due Date": ("due date", "payment due date"),
    "Currency": ("currency",),
    "Subtotal": ("subtotal", "sub total"),
    "Tax": ("tax", "tax total", "total tax"),
    "Total": ("grand total", "invoice total", "total amount", "total", "amount paid", "deposit total", "payment amount", "check amount", "cheque amount"),
    "Opening Balance": ("opening balance", "beginning balance", "previous balance", "balance brought forward"),
    "Closing Balance": ("closing balance", "ending balance", "new balance", "balance carried forward"),
    "Period Start": ("period start", "statement start"),
    "Period End": ("period end", "statement end"),
    "Party": ("pay to the order of", "payee", "paid to", "received from", "payer"),
    "Payment Method": ("payment method", "paid by", "tender"),
    "Gross Sales": ("gross sales",), "Net Sales": ("net sales",),
    "Discounts": ("discounts",), "Refunds": ("refunds",),
}
MONEY = {"Subtotal", "Tax", "Total", "Opening Balance", "Closing Balance", "Gross Sales", "Net Sales", "Discounts", "Refunds"}


def _candidate(field, value):
    if field in MONEY:
        # No locale/currency guessing: accept only explicit decimal notation.
        if not re.fullmatch(r"-?\d{1,12}(?:\.\d{1,2})?", value):
            return None
        try:
            return str(Decimal(value).quantize(Decimal("0.01")))
        except InvalidOperation:
            return None
    if field == "Account Last Four":
        return value if re.fullmatch(r"[0-9]{4}",value) else None
    if field == "Institution":
        return value if 1<=len(value)<=100 and all(ord(c)>=32 and ord(c)!=127 for c in value) else None
    if field == "Currency":
        return value if re.fullmatch(r"[A-Z]{3}", value) else None
    if field in ("Date", "Due Date", "Period Start", "Period End"):
        from datetime import date
        try:
            return value if date.fromisoformat(value).isoformat() == value else None
        except ValueError:
            return None
    return value if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./_-]{0,59}", value) else None


# Invoices often have column headings above their values rather than
# colon-delimited text. Keep this parser separate from statement extraction.
INVOICE_KINDS = {kind for kind, schema in CATALOG.items() if schema[0] == INVOICE}
INVOICE_ALIASES = {
    **{field: ALIASES.get(field, ()) for field in INVOICE},
    "Reference": (*ALIASES["Reference"], "invoice no #", "invoice #", "invoice no.", "invoice num", "invoice #.", "invoice id", "invoice ref", "invoice reference", "invoice #:", "inv no", "inv no.", "inv #", "bill #", "bill no.", "receipt #"),
    "Date": (*ALIASES["Date"], "issued date", "issue date", "date issued", "invoice issued", "invoice dated"),
    "Due Date": (*ALIASES["Due Date"], "invoice due date", "date due", "bill due", "due on"),
    "Subtotal": (*ALIASES["Subtotal"], "sub-total"),
    "Tax": (*ALIASES["Tax"], "sales tax", "vat", "gst"),
    "Total": (*ALIASES["Total"], "invoice amount", "total including tax", "total incl. tax"),
    "Party": ("bill to", "billed to", "billing to", "customer", "customer name", "vendor", "vendor name", "supplier", "supplier name", "student", "sold to", "issued to"),
}
_INVOICE_LABELS = sorted(
    ((alias, field) for field, aliases in INVOICE_ALIASES.items() for alias in aliases),
    key=lambda item: -len(item[0]),
)
_MONEY_TOKEN = r"-?(?:USD|CAD|AUD|NZD|GBP|EUR|PKR|US\$|CA\$|C\$|A\$|\$|£|€)?[ \t]*-?(?:\d{1,12}|\d{1,3}(?:,\d{3}){1,3})(?:\.\d{1,2})?"


def _party_value(value):
    return (2 <= len(value) <= 100 and any(c.isalpha() for c in value)
            and all(ord(c) >= 32 and ord(c) != 127 for c in value)
            and not re.fullmatch(r"(?:tax |commercial |sales |purchase )?invoice|bill|receipt|statement|description|customer|vendor|supplier|name|address|date|total|payment terms", value.strip(), re.I)
            and not _invoice_label(value))


def _invoice_label(cell):
    cell = cell.strip().rstrip(":").strip().casefold()
    return next((field for alias, field in _INVOICE_LABELS if cell == alias), None)


def _layout_cells(line):
    return [(m.start(), m.group().strip()) for m in re.finditer(r"\S(?:.*?\S)?(?= {2,}|\t|$)", line.expandtabs(8))]


def invoice_evidence(text):
    """Collect explicit labels and aligned next-row values without guessing."""
    candidates = {field: [] for field in INVOICE}
    lines = text.replace("\r", "").split("\n")
    for index, raw in enumerate(lines):
        line = raw.expandtabs(8)
        cells = _layout_cells(line)
        header_row = sum(_invoice_label(cell) is not None for _, cell in cells) >= 2
        for ci, (start, cell) in enumerate(cells):
            field = _invoice_label(cell)
            if field:
                # Prefer a value on the same row in the next cell, unless it
                # is another label or an unrelated table heading.
                next_cell = cells[ci+1][1] if ci+1<len(cells) else ""
                if not header_row and next_cell and not _invoice_label(next_cell) and (field == "Party" or _invoice_candidate(field, next_cell) is not None or (field in ("Date", "Due Date") and re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}", next_cell))):
                    candidates[field].append(next_cell)
                    continue
                # A header row can contain other, unknown column labels.
                # Match its value by column position, not by value order.
                for following in lines[index+1:index+3]:
                    if not following.strip():
                        continue
                    below = _layout_cells(following)
                    # A blank amount on a summary row is missing, not the
                    # amount from the next labelled summary (e.g. Sales Tax
                    # followed by Total). Never cross another explicit label.
                    if any(_invoice_label(value) or any(
                            re.match(re.escape(alias) + r"(?:[ \t]*[:#]|[ \t]+)", value, re.I)
                            for alias, _ in _INVOICE_LABELS)
                           for _, value in below):
                        break
                    limit = cells[ci+1][0] if ci+1<len(cells) else start+42
                    aligned = [(abs(pos-start), value) for pos,value in below
                               if start-3<=pos<limit and not _invoice_label(value)]
                    if aligned:
                        value = min(aligned)[1]
                        if field != "Reference" or re.search(r"\d", value):
                            candidates[field].append(value)
                    break
                continue
            for alias, label_field in _INVOICE_LABELS:
                match = re.fullmatch(re.escape(alias)+r"(?:[ \t]*[:#][ \t]*|[ \t]+)(.{1,100})", cell, re.I)
                if match:
                    value = match.group(1).strip()
                    if label_field != "Reference" or re.search(r"\d", value) or ":" in cell:
                        candidates[label_field].append(value)
                    break
    # Some printed invoices label the number simply "INVOICE: 00012".
    # Require an inline colon and a numeric component; a title is not an ID.
    for line in lines:
        for _, cell in _layout_cells(line):
            match = re.fullmatch(r"(?i)(?:invoice|bill)\s*:\s*([A-Za-z0-9][A-Za-z0-9./_-]{0,59})", cell)
            if match and re.search(r"\d", match.group(1)):
                candidates["Reference"].append(match.group(1))
    return candidates


def _invoice_candidate(field, value):
    if field in MONEY:
        if not re.fullmatch(_MONEY_TOKEN, value):
            return None
        clean = re.sub(r"(?:USD|CAD|AUD|NZD|GBP|EUR|PKR|US\$|CA\$|C\$|A\$|\$|£|€|[ \t,])", "", value)
        return _candidate(field, clean)
    if field in ("Date", "Due Date", "Period Start", "Period End"):
        iso = _candidate(field, value)
        if iso:
            return iso
        # Written month names explicitly determine date order.
        from datetime import datetime
        for fmt in ("%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y",
                    "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%B-%Y"):
            try:
                return datetime.strptime(value, fmt).date().isoformat()
            except ValueError:
                pass
        match = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", value)
        if not match:
            return None
        first, second, year = map(int, match.groups())
        # Only normalize a numeric date when its order is unambiguous.
        if first <= 12 and second <= 12 and first != second:
            return None
        month, day = (second, first) if first > 12 else (first, second)
        try:
            return date(year, month, day).isoformat()
        except ValueError:
            return None
    if field == "Party":
        # Printed names are evidence, not verified QuickBooks ListIDs.
        return None
    return _candidate(field, value)


def invoice_review_notes(text):
    evidence = invoice_evidence(text)
    notes = {}
    for field in ("Date", "Due Date"):
        dates = sorted(set(v for v in evidence[field]
                           if re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}", v)
                           and _invoice_candidate(field, v) is None))
        if dates:
            notes[field] = dates[:5]
    # Retain payment terms and currency marks as printed evidence, not
    # an inferred due date or ISO currency.
    if re.search(r"(?i)\bdue on receipt\b", text):
        notes["Payment terms"] = ["Due on Receipt"]
    marks = sorted({m.group(0) for field in MONEY for value in evidence.get(field, [])
                    for m in re.finditer(r"US\$|CA\$|C\$|A\$|\$|£|€", value)})
    if marks and not evidence["Currency"]:
        notes["Printed currency symbol (confirm currency)"] = marks[:5]
    balances = re.findall(r"(?im)^[ \t]*(?:amount due|balance due|total due)[ \t]*[: ]+[ \t]*([^\r\n]{1,60})$", text)
    if balances:
        notes["Printed outstanding amount (not invoice total)"] = sorted(set(v.strip() for v in balances))[:5]
    amounts = review_fields(text, "Invoice (direction unverified)")
    if not evidence["Tax"] and amounts.get("Subtotal") == amounts.get("Total") and amounts.get("Total"):
        notes["Tax"] = ["Not printed; confirm whether zero applies"]
    elif all(field in amounts for field in ("Subtotal", "Tax", "Total")):
        if Decimal(amounts["Subtotal"]) + Decimal(amounts["Tax"]) != Decimal(amounts["Total"]):
            notes["Amount check"] = ["Subtotal plus tax differs from total; verify discounts, fees or extraction"]
    parties = sorted(set(v for v in evidence["Party"] if _party_value(v)))
    if parties:
        notes["Printed party (verify direction and master ID)"] = parties[:5]
    # Distinguish an explicitly labelled recipient from a supplier. Never
    # infer the issuer from a logo or an unrelated name elsewhere on a page.
    role_aliases = {"Printed customer": ("bill to", "billed to", "billing to", "customer name", "customer", "student", "sold to", "issued to"),
                    "Printed vendor": ("vendor name", "vendor", "supplier name", "supplier", "seller name", "seller", "invoice from")}
    lines = text.replace("\r", "").split("\n")
    for role, aliases in role_aliases.items():
        names = set()
        for i, line in enumerate(lines):
            cells = _layout_cells(line)
            for ci, (pos, cell) in enumerate(cells):
                for alias in aliases:
                    match = re.fullmatch(re.escape(alias) + r"\s*:\s*(.{1,100})", cell, re.I)
                    value = match.group(1).strip() if match else ""
                    if cell.strip().rstrip(":").casefold() == alias:
                        if ci+1<len(cells) and _party_value(cells[ci+1][1]):
                            value=cells[ci+1][1]
                        following = lines[i+1:i+3] if not value else []
                        for next_line in following:
                            if not next_line.strip():
                                continue
                            aligned = [v for x,v in _layout_cells(next_line) if pos-3<=x<=pos+8]
                            if len(aligned)==1:
                                value = aligned[0]
                            break
                    if value and _party_value(value):
                        names.add(value)
        if names:
            notes[role] = sorted(names)[:5]
    return notes


def numeric_date(value, order):
    a, b, year = map(int, re.split(r"[/-]", value))
    return date(year, a if order == "mdy" else b, b if order == "mdy" else a).isoformat()


def statement_period(text):
    """Only infer date order from a unique, explicitly printed period."""
    token = r"\d{1,2}[/-]\d{1,2}[/-]\d{4}"
    period = re.findall(r"(?im)^[ \t]*statement period[ \t]*:?[ \t]*(?:\n[ \t]*)?(" + token +
                        r")[ \t]*(?:to|through|–|—| - )[ \t]*(" + token + r")", text)
    # US-style statements often print a written date range before the
    # account number rather than a labelled numeric period.
    if not period:
        named = r"[A-Za-z]{3,9}[ \t]+\d{1,2},?[ \t]+\d{4}"
        pairs = re.findall(r"(?im)^[ \t]*(?:statement period[ \t]*:?[ \t]*|for[ \t]+)?(" + named +
                           r")[ \t]*(?:to|through|–|—| - )[ \t]*(" + named +
                           r")(?=[ \t]*(?:$|[\r\n])|[ \t]{2,}account[ \t]+number\b)", text)
        valid = set()
        for first, last in pairs:
            start = _invoice_candidate("Period Start", first)
            end = _invoice_candidate("Period End", last)
            if not start or not end or not 0 <= (date.fromisoformat(end)-date.fromisoformat(start)).days <= 366:
                return None
            valid.add(("mdy", start, end))
        return next(iter(valid)) if len(valid) == 1 else None
    if len(set(period)) != 1:
        return None
    start, end = period[0]
    results = []
    for order in ("mdy", "dmy"):
        try:
            dates = [numeric_date(value, order) for value in (start, end)]
            if dates[0] <= dates[1] and (date.fromisoformat(dates[1]) - date.fromisoformat(dates[0])).days <= 366:
                results.append((order, *dates))
        except ValueError:
            pass
    return results[0] if len(results) == 1 else None


def statement_date(value, period=None):
    normalized = _invoice_candidate("Date", value)
    if period and re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}", value):
        order, start, end = period
        normalized = numeric_date(value, order)
    # A two-digit year is not a century hint. Resolve it only inside
    # the explicitly printed period and established numeric date order.
    if period and re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{2}", value):
        order, start, end = period
        a, b, short_year = map(int, re.split(r"[/-]", value))
        candidates = []
        for year in range(date.fromisoformat(start).year, date.fromisoformat(end).year+1):
            if year % 100 != short_year:
                continue
            try:
                candidate = date(year, a if order == "mdy" else b, b if order == "mdy" else a).isoformat()
                if start <= candidate <= end:
                    candidates.append(candidate)
            except ValueError:
                pass
        normalized = candidates[0] if len(candidates) == 1 else None
    if normalized and period and not period[1] <= normalized <= period[2]:
        raise ValueError("Date outside statement period")
    if not normalized:
        raise ValueError("Ambiguous date")
    return normalized


def _general_candidate(field, value):
    if field in MONEY or field in ("Date", "Period Start", "Period End"):
        return _invoice_candidate(field, value)
    if field == "Party":
        return value if _party_value(value) else None
    if field == "Payment Method":
        return value if re.fullmatch(r"(?i)(?:cash|cheque|check|bank transfer|credit card|debit card|ach|wire|card|online transfer)", value) else None
    return _candidate(field, value)


def _boa_summary_candidates(text):
    """Recognize the printed Bank of America first-page summary only.

    Keep all values as review candidates. Never derive a currency code
    from a dollar symbol or an account number from a file name.
    """
    first = text.split("\f", 1)[0]
    if not re.search(r"(?im)^[ \t]*Bank of America,[ \t]*N\.A\.[ \t]*$", first):
        return {}
    evidence = {"Institution": ["Bank of America, N.A."],
                "Opening Balance": [], "Closing Balance": [],
                "Account Last Four": []}
    period = statement_period(text)
    for line in first.splitlines():
        cells = _layout_cells(line)
        if len(cells) >= 2:
            label = cells[0][1]
            match = re.fullmatch(r"(?i)(Beginning|Ending) balance on (.+)", label)
            if match:
                field = "Opening Balance" if match[1].casefold() == "beginning" else "Closing Balance"
                boundary = _invoice_candidate("Date", match[2])
                if not period or boundary != period[1 if field == "Opening Balance" else 2]:
                    # Conflicting or unverified dated summary is not evidence.
                    evidence[field].append("")
                else:
                    evidence[field].append(cells[1][1])
        # Account label may share a line with the printed statement period.
        # Accept only a bounded, complete account number cell, retain last four.
        account = re.search(r"(?i)(?:^|[ \t]{2,})account[ \t]+number[ \t]*:[ \t]*"
                            r"([0-9xX*•-]+(?:[ \t][0-9xX*•-]+)*)(?=[ \t]{2,}|[ \t]*$)", line)
        if account:
            compact = re.sub(r"[ \t-]", "", account[1])
            if re.fullmatch(r"(?:[0-9xX*•]{2,26})[0-9]{4}", compact):
                evidence["Account Last Four"].append(compact[-4:])
    return evidence


def review_fields(text, kind):
    if kind not in CATALOG:
        raise ValueError("Unsupported document review type")
    if kind in INVOICE_KINDS:
        values = {}
        evidence = invoice_evidence(text)
        for field, candidates in evidence.items():
            normalized = {_invoice_candidate(field, v.strip()) for v in candidates}
            if len(normalized) == 1 and None not in normalized:
                values[field] = normalized.pop()
        # Do not infer a zero tax from a blank field or replace printed
        # amounts. Arithmetic disagreements need an explicit review.
        return values
    values = {}
    bank_summary = _boa_summary_candidates(text) if kind == "Bank Statement" else {}
    for field in CATALOG[kind][0]:
        candidates = list(bank_summary.get(field, ()))
        for alias in ALIASES.get(field, ()):
            candidates.extend(re.findall(
                r"(?im)^[ \t]*" + re.escape(alias) + r"[ \t]*:[ \t]*([^\r\n]{1,100})$", text
            ))
        if kind in ("Bank Statement", "Credit Card Statement", "Loan Statement"):
            for alias in ALIASES.get(field, ()):
                candidates.extend(re.findall(r"(?im)^[ \t]*"+re.escape(alias)+r"[ \t]{2,}([^\r\n]{1,100})$", text))
            if field == "Account Last Four":
                candidates.extend(re.findall(r"(?im)^[ \t]*(?:account|card)(?:[ \t]+(?:number|no\.?|#))?[ \t]*[:#]?[ \t]*(?:[xX*•-][ \t]*){2,}(\d{4})[ \t]*$", text))
        normalized = [_general_candidate(field, v.strip()) for v in candidates]
        distinct = set(normalized)
        if len(distinct) == 1 and None not in distinct:
            values[field] = normalized[0]
    if kind in ("Bank Statement", "Credit Card Statement", "Loan Statement"):
        # The opening/closing balance may be an explicit labelled row in a
        # printed transaction table rather than a separate summary field.
        # Accept a single monetary cell and no transaction amount.
        summaries = {"Opening Balance": [], "Closing Balance": []}
        in_table = False
        for line in text.splitlines():
            cells = [v.strip() for v in (line.split("|") if "|" in line else line.split("\t") if "\t" in line else [v for _,v in _layout_cells(line)]) if v.strip()]
            if not cells:
                continue
            lowered = {v.casefold() for v in cells}
            if "balance" in lowered and ("date" in lowered or "transaction date" in lowered):
                in_table = True
                continue
            if not in_table or len(cells)!=3:
                continue
            name = cells[1].casefold()
            field = next((key for key in summaries if name in ALIASES[key]),None)
            if field and _invoice_candidate("Date", cells[0]):
                summaries[field].append(_general_candidate(field,cells[2]))
        for field, candidates in summaries.items():
            distinct = set(candidates)
            if len(distinct)==1 and None not in distinct:
                value=distinct.pop()
                if field in values and values[field]!=value:
                    del values[field]
                elif field not in values and not bank_summary.get(field):
                    values[field]=value
        period = statement_period(text)
        if period:
            for field, value in zip(("Period Start", "Period End"), period[1:]):
                if field not in values:
                    values[field] = value
    return values


# Additional source evidence is deliberately separate from the immutable
# accounting payload. A printed amount is not a posting instruction.
PRINTED_FIELDS = {
    "Bank Statement": {
        "Account holder": ("account holder", "account name", "customer name"),
        "Branch": ("branch", "branch name"),
        "Total deposits": ("total deposits", "deposits and other additions", "total credits", "total money in"),
        "Total withdrawals": ("total withdrawals", "withdrawals and other subtractions", "total debits", "total money out"),
        "Checks": ("checks", "checks paid", "total checks", "cheques paid"),
        "Service charges": ("service fees", "total service fees", "service charges", "bank charges"),
        "Interest": ("interest earned", "interest paid", "interest credited"),
    },
    "Credit Card Statement": {
        "Cardholder": ("cardholder", "cardholder name", "card member name", "account holder"),
        "Purchases": ("purchases", "total purchases", "purchases and adjustments"),
        "Payments and credits": ("payments and credits", "payments and other credits", "total payments and credits"),
        "Payments": ("payments", "total payments"),
        "Credits": ("credits", "total credits", "refunds"),
        "Cash advances": ("cash advances", "total cash advances"),
        "Fees": ("fees charged", "total fees", "fees"),
        "Interest": ("interest charged", "total interest", "interest charge"),
        "Minimum payment": ("minimum payment due", "minimum payment", "minimum amount due"),
        "Payment due date": ("payment due date", "due date"),
        "Credit limit": ("credit limit", "credit line"),
        "Available credit": ("available credit", "available credit limit"),
    },
    "Deposit Slip": {
        "Bank": ("bank name", "bank", "financial institution"),
        "Branch": ("branch", "branch name"),
        "Account holder": ("account holder", "account name", "depositor name", "deposited by"),
        "Cash": ("cash", "cash total", "total cash"),
        "Cheques": ("cheques", "checks", "total cheques", "total checks", "cheque total"),
        "Less cash received": ("less cash received", "less cash", "cash back"),
    },
}
INVOICE_PRINTED_FIELDS = {
    "Payment terms": ("payment terms", "terms"),
    "Purchase order": ("purchase order", "purchase order number", "po number", "po no", "po #", "p.o. number"),
    "Billing address": ("billing address", "bill to address"),
    "Shipping address": ("shipping address", "ship to address"),
    "Supplier address": ("supplier address", "vendor address", "seller address"),
    "Discount": ("discount", "total discount", "discount amount"),
    "Shipping": ("shipping", "shipping charges", "freight", "delivery charges"),
    "Amount paid": ("amount paid", "total paid", "payments received"),
    "Balance due": ("balance due", "amount due", "total due"),
}
PRINTED_AMOUNT_FIELDS = {"Total deposits", "Total withdrawals", "Checks", "Service charges",
    "Interest", "Purchases", "Payments and credits", "Payments", "Credits", "Cash advances",
    "Fees", "Minimum payment", "Credit limit", "Available credit", "Cash", "Cheques",
    "Less cash received", "Discount", "Shipping", "Amount paid", "Balance due"}


def printed_review_fields(text, kind):
    """Read explicitly labelled supplemental values; preserve conflicts.

    Use one-line labels or separate fixed-width cells. Do not infer amounts
    from a filename, a logo, an unlabeled number or an unrelated table row.
    The first page is the summary for statements; invoices may span pages.
    """
    aliases = INVOICE_PRINTED_FIELDS if kind in INVOICE_KINDS else PRINTED_FIELDS.get(kind, {})
    if not aliases:
        return {}
    source = text.split("\f", 1)[0] if kind in ("Bank Statement", "Credit Card Statement") else text
    result = {}
    for field, names in aliases.items():
        values = set()
        for line in source.splitlines():
            cells = _layout_cells(line)
            for index, (_, cell) in enumerate(cells):
                for name in names:
                    match = re.fullmatch(re.escape(name) + r"\s*:\s*(.{1,160})", cell, re.I)
                    value = match[1].strip() if match else ""
                    if cell.rstrip(":").strip().casefold() == name and index+1 < len(cells):
                        value = cells[index+1][1]
                    # Dated BOA summary labels are already handled by the
                    # core header parser. Printed totals remain separate.
                    if not value or len(value)>160 or any(ord(ch)<32 or ord(ch)==127 for ch in value):
                        continue
                    if field in PRINTED_AMOUNT_FIELDS:
                        # Accept a printed minus sign or currency symbol, but
                        # do not interpret its sign convention or currency.
                        if not re.fullmatch(_MONEY_TOKEN, value):
                            continue
                    elif field == "Payment due date":
                        if not (_invoice_candidate("Due Date", value) or re.fullmatch(r"\d{1,2}[/-]\d{1,2}[/-]\d{4}",value)):
                            continue
                    elif field in ("Account holder", "Cardholder", "Bank", "Branch"):
                        if not _party_value(value):
                            continue
                    values.add(value)
        if values:
            result[field] = sorted(values)[:5]
    if kind in INVOICE_KINDS and re.search(r"(?i)\bdue on receipt\b",text):
        result.setdefault("Payment terms", ["Due on Receipt"])
    return result

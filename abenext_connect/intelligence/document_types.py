"""Provider-neutral review schemas. Candidate routes are not posting commands."""
from decimal import Decimal, InvalidOperation
import re

INVOICE = ("Reference", "Date", "Due Date", "Party", "Currency", "Subtotal", "Tax", "Total")
LINES = ("Description", "Quantity", "Rate", "Amount", "QuickBooks Item/Account")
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
    "Reference": ("invoice number", "invoice no", "bill number", "bill no", "reference", "report reference", "receipt number"),
    "Institution": ("institution", "bank name", "card issuer"),
    "Account Last Four": ("account last four", "last four digits", "card last four"),
    "Date": ("invoice date", "bill date", "date", "report date", "sales date"),
    "Due Date": ("due date", "payment due date"),
    "Currency": ("currency",),
    "Subtotal": ("subtotal", "sub total"),
    "Tax": ("tax", "tax total", "total tax"),
    "Total": ("grand total", "invoice total", "total amount", "total"),
    "Opening Balance": ("opening balance", "beginning balance"),
    "Closing Balance": ("closing balance", "ending balance"),
    "Period Start": ("period start", "statement start"),
    "Period End": ("period end", "statement end"),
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


def review_fields(text, kind):
    if kind not in CATALOG:
        raise ValueError("Unsupported document review type")
    values = {}
    for field in CATALOG[kind][0]:
        candidates = []
        for alias in ALIASES.get(field, ()):
            candidates.extend(re.findall(
                r"(?im)^[ \t]*" + re.escape(alias) + r"[ \t]*:[ \t]*([^\r\n]{1,100})$", text
            ))
        normalized = [_candidate(field, v.strip()) for v in candidates]
        distinct = set(normalized)
        if len(distinct) == 1 and None not in distinct:
            values[field] = normalized[0]
    return values

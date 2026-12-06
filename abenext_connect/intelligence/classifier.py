"""Pure, review-first document classification. No I/O, Frappe or posting.

Adapted from the owner-supplied legacy DMS classifier. A category is a
suggestion, not authorization to create or post any financial transaction.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

MAX_TEXT_CHARS = 28_000
# Full-document extraction has its own aggregate ceiling; preview/manual
# review retains the smaller limit and per-page extraction remains bounded.
MAX_FULL_TEXT_CHARS = 120_000


@dataclass(frozen=True)
class Classification:
    category: str
    document_type: str | None
    confidence: str
    reason: str


def _has(text: str, pattern: str) -> bool:
    return re.search(pattern, text, re.I) is not None


def _review(reason: str) -> Classification:
    return Classification("Other", None, "Needs Review", reason)


def classify_text(text: str, *, full_document: bool = False) -> Classification:
    if not isinstance(text, str):
        raise TypeError("Document text must be a string")
    limit = MAX_FULL_TEXT_CHARS if full_document else MAX_TEXT_CHARS
    if full_document and len(text) > limit:
        raise ValueError("Full text exceeds review limit; split document")
    t = re.sub(r"\s+", " ", text[:limit]).strip()
    if len(t) < 50:
        return _review("Not enough readable content")
    matches: list[Classification] = []

    def match(category: str, kind: str | None, reason: str) -> None:
        matches.append(Classification(category, kind, "High", reason))

    def has(pattern: str) -> bool:
        return _has(t, pattern)

    if has(r"\b(?:form\s*)?1040(?:[- ]sr)?\b|u\.s\. individual income tax return"):
        match("Personal Tax Returns", None, "Individual tax return")
    if has(r"\b(?:form\s*)?(?:1120[- ]s?|1065)\b|u\.s\. (?:corporation|partnership) income tax return"):
        match("Business Tax Returns", None, "Business tax return")
    if has(r"\bpay\s?(?:stub|slip)\b|\bpayroll (?:register|summary|report)\b") or (
        has(r"\b(?:employee|pay period|pay date)\b")
        and has(r"\b(?:gross pay|net pay|earnings|deductions|withholdings)\b")
        and has(r"\b(?:salary|wages|payroll)\b")
    ):
        match("Payroll", None, "Payroll or payslip")
    card = has(r"\bcredit card statement\b|\bcardmember statement\b") or (
        has(r"\b(?:minimum payment due|minimum amount due)\b")
        and has(r"\b(?:credit limit|payment due date|new balance|purchases and adjustments)\b")
    )
    bank = has(r"\bbank (?:account )?statement\b") or (
        has(r"\b(?:account summary|statement period|statement of account)\b")
        and has(r"\b(?:beginning balance|opening balance|previous balance|balance brought forward)\b")
        and has(r"\b(?:ending balance|closing balance|current balance)\b")
        and has(r"\b(?:deposits|withdrawals|withdraws|debits|credits|money in|money out)\b")
    )
    accounting = "Accounting & Bookkeeping"
    if card:
        match(accounting, "Credit Card Statement", "Credit card statement")
    if bank and not card:
        match(accounting, "Bank Statement", "Bank statement")
    if not card and not bank:
        if (
            has(r"\bvendor\s+bill\b")
            and has(r"\bbill\s*(?:no\.?|number|#)")
            and has(r"\b(?:vendor|supplier)\b")
            and has(r"\bbill\s+to\b") and has(r"\btotal\b")
        ):
            match(accounting, "Vendor Bill", "Explicit vendor bill; review required")
        elif has(r"\b(?:sales invoice|purchase invoice|tax invoice|commercial invoice|invoice)\b") and has(
            r"\b(?:amount due|balance due|grand total|invoice total|subtotal|total amount|bill to|billed to)\b"
        ) or (has(r"\b(?:invoice|bill)\s*:\s*[A-Za-z0-9._/-]*\d") and has(r"\b(?:description|quantity|hours|rate)\b") and has(r"\btotal\b")):
            match(accounting, None, "Invoice direction needs review")
        elif has(r"\b(?:deposit slip|deposit receipt)\b") and has(r"\b(?:deposit total|total deposit|deposit amount|received from)\b"):
            match(accounting, "Deposit Slip", "Deposit document; match existing receipts")
        elif has(r"\b(?:payment voucher|payment advice)\b") and has(r"\b(?:paid to|payee|payment amount|amount paid|voucher no)\b"):
            match(accounting, "Payment Voucher", "Payment document; match existing bill or invoice")
        elif has(r"\bpay to the order of\b") and has(r"\b(?:check|cheque|dollars)\b"):
            match(accounting, "Cheque", "Printed cheque; verify existing transaction")
        elif has(r"\b(?:sales receipt|tax receipt)\b") and has(r"\b(?:receipt number|receipt no|amount paid|total)\b"):
            match(accounting, "Sales Receipt", "Explicit receipt; review direction")
        elif has(r"\b(?:expense receipt|purchase receipt)\b") and has(r"\b(?:amount paid|total|payment method)\b"):
            match(accounting, "Expense Receipt", "Expense receipt; confirm payment")
        elif has(r"\b(?:merchant settlement report|merchant settlement summary)\b") and has(r"\b(?:settlement|payout)\b") and has(r"\b(?:gross|net|fees)\b"):
            match(accounting, None, "Merchant settlement; review required")
        elif has(r"\b(?:POS sales summary|point of sale sales summary|POS sales report)\b") and has(r"\b(?:cash|card|payment method)\b") and has(r"\b(?:sales|total)\b"):
            match(accounting, None, "POS sales summary; review required")
        elif has(r"\b(?:summary by date|daily sales (?:summary|report)|sales by day)\b") and has(
            r"\b(?:cash|card|credit|visa|mastercard)\b"
        ) and has(r"\b(?:sales|total|revenue)\b"):
            match(accounting, None, "Daily sales summary; review required")
        elif has(r"\b(?:trial balance|general ledger|reconciliation report|profit and loss statement|balance sheet)\b") and has(
            r"\b(?:debit|credit|assets|liabilities|account|net income)\b"
        ):
            match(accounting, None, "Accounting report")
    if not matches:
        return _review("No reliable accounting, payroll or tax signature")
    if len({(item.category, item.document_type) for item in matches}) > 1:
        return _review("Conflicting content types; manual review required")
    result = matches[0]
    if result.category == accounting and result.document_type is None:
        return Classification(result.category, None, "Needs Review", result.reason)
    return result

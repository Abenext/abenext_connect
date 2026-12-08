"""Independent review, immutable evidence and conservative transaction validation.

Approval is document review only, not permission to post to QuickBooks.
"""
import hashlib
import json
from datetime import date
from decimal import Decimal
import re

from .draft_policy import normalize_review
from abenext_connect.finance import transaction_review as tx


def fingerprint(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def freeze(payload, configuration, revision, source_digest, snapshot="", validation=None):
    clean = normalize_review(payload["kind"], payload["fields"], payload["rows"])
    return fingerprint(configuration, revision, source_digest, snapshot, clean, validation or {})


def independent(actor, requester, reviewer):
    return bool(actor and actor != "Guest" and actor != requester and actor == reviewer)


def valid_note(note):
    if not isinstance(note, str) or not 1 <= len(note.strip()) <= 1000 or "\x00" in note:
        raise ValueError("Enter a review note (1–1000 characters).")
    return note.strip()


def _identity(records, kind, selected):
    matches = [row for row in records if row["kind"] == kind and row["active"] is True
               and row["list_id"] == selected]
    if len(matches) != 1:
        raise ValueError("Use an active, exact QuickBooks "+kind+" ListID from the selected snapshot.")
    return matches[0]


def validate(payload, configuration, source_digest, requester, snapshot_records=None):
    """Invoice and bill arithmetic only; other schemas remain review-only.

    Use exact provider ListIDs from an explicitly selected snapshot. No live
    verification, tax calculation, transaction lookup, or posting.
    """
    clean = normalize_review(payload["kind"], payload["fields"], payload["rows"])
    kind, fields, rows = clean["kind"], clean["fields"], clean["rows"]
    if kind in ("Bank Statement", "Credit Card Statement"):
        from abenext_connect.finance.statement_reconcile import statement
        result=statement(clean)
        if not result["balanced"]:
            raise ValueError("Statement opening/closing or running balance does not reconcile.")
        return {"mode":"Statement balance validation", "posting_enabled":False,
                "duplicate_key":"", "statement_summary":{k:v for k,v in result.items() if k!="movements"},
                "warnings":["Arithmetic reconciles; existing QuickBooks register transactions have not been independently verified."]}
    if kind in ("Daily Sales Report","POS Sales Summary","Merchant Settlement Report"):
        from abenext_connect.finance.sales_review import check
        result=check(clean)
        if not result["all_compared_totals_match"]:
            raise ValueError("Tender totals differ from reported gross, tax, refunds or net amounts; reconcile manually before approval.")
        return {"mode":"Sales report tender-total comparison","posting_enabled":False,
                "duplicate_key":"","sales_summary":result,
                "warnings":["Explicit gross, tax, refund and net row sums match reported totals. Report tax/discount basis, fees, underlying sales and settlement are not independently verified."]}
    if kind not in ("Sales Invoice", "Vendor Bill"):
        if not any(fields.values()) and not rows:
            raise ValueError("Enter document review data.")
        return {"mode":"Document review only", "posting_enabled":False,
                "duplicate_key":"", "warnings":["No financial transaction validation for this document type."]}
    if snapshot_records is None:
        raise ValueError("Select a saved QuickBooks master snapshot.")
    if fields["Tax"] not in ("", "0", "0.0", "0.00"):
        raise ValueError("Taxed invoices/bills require a future tax-aware validator.")
    if fields["Due Date"]:
        due = date.fromisoformat(fields["Due Date"])
        if due.isoformat() != fields["Due Date"] or due < date.fromisoformat(fields["Date"]):
            raise ValueError("Invalid due date.")
    party = _identity(snapshot_records, "Customer" if kind == "Sales Invoice" else "Vendor", fields["Party"])
    lines = []
    for row in rows:
        if row.get("QuickBooks Account"):
            _identity(snapshot_records, "Account", row["QuickBooks Account"])
            raise ValueError("Explicit account lines or overrides require a future account-aware validator. Remove the account for service-item validation.")
        item = _identity(snapshot_records, "Item", row["QuickBooks Item/Account"])
        # Only verified service-item identity metadata is supported here.
        if item["subtype"] != "ItemService":
            raise ValueError("Only service-item line validation is available at this checkpoint.")
        lines.append({"item_id":item["list_id"],"quantity":row["Quantity"],
                      "rate":row["Rate"],"amount":row["Amount"]})
    prepared = tx.prepare(mapping=configuration, source_digest=source_digest,
                          kind=kind, party_id=party["list_id"], reference=fields["Reference"],
                          posting_date=fields["Date"],currency=fields["Currency"],lines=lines,
                          total=fields["Total"],requested_by=requester)
    if fields["Subtotal"] and tx._money(fields["Subtotal"]) != Decimal(prepared.total):
        raise ValueError("Subtotal does not equal validated total.")
    duplicate = fingerprint(configuration, kind, party["list_id"], prepared.reference.casefold())
    return {"mode":"Simple service-item arithmetic and snapshot identity", "posting_enabled":False,
            "duplicate_key":duplicate, "transaction_digest":prepared.digest,
            "warnings":["Snapshot identities are not live verified. Existing QuickBooks transactions, tax, currency and posting permissions are not checked."]}


def invoice_identity(kind, fields):
    """A potential duplicate requires direction, exact master ID and reference."""
    import unicodedata
    if kind not in ("Sales Invoice", "Vendor Bill") or not isinstance(fields, dict):
        return None
    party, reference = fields.get("Party", ""), fields.get("Reference", "")
    if not isinstance(party, str) or not isinstance(reference, str):
        return None
    party, reference = party.strip(), unicodedata.normalize("NFC", reference).strip().casefold()
    if not party or not reference:
        return None
    return kind, party, reference

def verify_frozen_decision(current, submitted, configuration, revision, source_digest, snapshot, validation, expected_digest):
    """Both the original submitted payload and the current draft must match."""
    if (freeze(current, configuration, revision, source_digest, snapshot, validation) != expected_digest
            or freeze(submitted, configuration, revision, source_digest, snapshot, validation) != expected_digest):
        raise ValueError("Frozen review evidence changed.")
    return True


def invoice_reference(kind, fields):
    """Reference-only candidates are not confirmed duplicates or party matches."""
    import unicodedata
    if kind not in ("Sales Invoice", "Vendor Bill", "Invoice (direction unverified)") or not isinstance(fields, dict):
        return None
    reference = fields.get("Reference")
    if not isinstance(reference, str):
        return None
    return unicodedata.normalize("NFC", reference).strip().casefold() or None


QC_KEYS=("source_header","transaction_rows","amounts_accounts")


def qc_attestation(checks):
    if not isinstance(checks,dict) or set(checks)!=set(QC_KEYS) or any(checks[key] is not True for key in QC_KEYS):
        raise ValueError("Complete all three QC checks for this saved revision.")
    return {key:True for key in QC_KEYS}


def invoice_arithmetic(payload, discount, freight):
    """Explicit review-only accounting arithmetic; no tax-rate inference."""
    from abenext_connect.finance.statement_reconcile import money
    clean=normalize_review(payload["kind"],payload["fields"],payload["rows"])
    if clean["kind"] not in ("Sales Invoice","Vendor Bill","Invoice (direction unverified)"):
        raise ValueError("Choose an invoice or bill.")
    fields=clean["fields"]
    subtotal,tax,total=(money(fields[key]) for key in ("Subtotal","Tax","Total"))
    discount,freight=money(discount),money(freight)
    if discount>subtotal or not clean["rows"]:
        raise ValueError("Check explicit discount and invoice lines.")
    lines=sum((money(row["Amount"]) for row in clean["rows"]),Decimal("0.00"))
    calculated=subtotal-discount+freight+tax
    return {"line_total":str(lines),"subtotal":str(subtotal),"tax":str(tax),"discount":str(discount),
            "freight":str(freight),"total":str(total),"calculated_total":str(calculated),
            "difference":str(total-calculated),"balanced":lines==subtotal and calculated==total,
            "posting_enabled":False,"review_only":bool(tax or discount or freight)}

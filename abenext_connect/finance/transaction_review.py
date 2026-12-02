"""Review-first invoice/bill arithmetic and approval, without provider posting.

Only simple, single-currency, positive item lines are supported here. Taxes,
credits, discounts, exchange rates and account mappings require separate
verified adapters. Extracted OCR values are never implicitly approved.
"""
from dataclasses import asdict, dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
import hashlib
import json
import re


def _money(value):
    if isinstance(value, (float, bool)):
        raise ValueError("Use exact decimal text")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError("Invalid amount") from exc
    if (not result.is_finite() or result < 0 or result > Decimal("999999999.99")
            or result.as_tuple().exponent < -2):
        raise ValueError("Unsupported currency amount")
    return result.quantize(Decimal("0.01"))


def _label(value, limit=140):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= limit or any(ord(c) < 32 for c in value):
        raise ValueError("Invalid required field")
    return value.strip()


@dataclass(frozen=True)
class Review:
    mapping: str
    source_digest: str
    kind: str
    party_id: str
    reference: str
    posting_date: str
    currency: str
    lines: tuple
    total: str
    requested_by: str
    status: str = "Draft"
    approved_by: str = ""
    approved_digest: str = ""

    @property
    def digest(self):
        data = asdict(self)
        for field in ("status", "approved_by", "approved_digest"):
            data.pop(field)
        return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def prepare(*, mapping, source_digest, kind, party_id, reference,
            posting_date, currency, lines, total, requested_by):
    if kind not in ("Sales Invoice", "Vendor Bill"):
        raise ValueError("Unsupported transaction kind")
    if not isinstance(source_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", source_digest):
        raise ValueError("Source document checksum required")
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Z]{3}", currency):
        raise ValueError("Three-letter currency code required")
    if not isinstance(posting_date, str) or date.fromisoformat(posting_date).isoformat() != posting_date:
        raise ValueError("ISO date required")
    if not isinstance(lines, (tuple, list)) or not 1 <= len(lines) <= 100:
        raise ValueError("1–100 item lines required")
    normalized = []
    for line in lines:
        if not isinstance(line, dict) or set(line) != {"item_id", "quantity", "rate", "amount"}:
            raise ValueError("Verified mapped item and amounts required")
        qty = _money(line["quantity"])
        rate, amount = _money(line["rate"]), _money(line["amount"])
        if qty <= 0 or amount <= 0 or qty * rate != amount:
            raise ValueError("Line total mismatch or unsupported precision")
        normalized.append((_label(line["item_id"]), str(qty), str(rate), str(amount)))
    actual = sum((Decimal(line[3]) for line in normalized), Decimal("0.00"))
    expected = _money(total)
    if actual != expected:
        raise ValueError("Document total mismatch")
    return Review(_label(mapping), source_digest, kind, _label(party_id),
                  _label(reference), posting_date, currency, tuple(normalized),
                  str(expected), _label(requested_by))


def submit(review, actor):
    if review.status != "Draft" or actor != review.requested_by:
        raise ValueError("Only the requester can submit a draft")
    return replace(review, status="Pending Approval")


def approve(review, actor, *, mapping):
    actor = _label(actor)
    if (review.status != "Pending Approval" or review.mapping != mapping
            or actor == review.requested_by):
        raise ValueError("Independent same-company approval required")
    return replace(review, status="Approved", approved_by=actor,
                   approved_digest=review.digest)


def reject(review, actor, *, mapping):
    _label(actor)
    if review.mapping != mapping or review.status not in ("Draft", "Pending Approval", "Approved"):
        raise ValueError("Invalid rejection")
    return replace(review, status="Rejected", approved_by="", approved_digest="")


def is_approved(review):
    return (review.status == "Approved" and bool(review.approved_by)
            and review.approved_by != review.requested_by
            and review.approved_digest == review.digest)

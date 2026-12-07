"""Single review-first document-text pipeline; no external AI or file posting."""
from dataclasses import asdict
import hashlib
import re
from .classifier import MAX_TEXT_CHARS, MAX_FULL_TEXT_CHARS, classify_text
from .document_types import catalog, review_fields, suggested_type, INVOICE_KINDS, invoice_review_notes, printed_review_fields
from .statement_rows import suggest_rows


def review_text(text, selected_kind=None, *, full_document=False):
    limit = MAX_FULL_TEXT_CHARS if full_document else MAX_TEXT_CHARS
    if not isinstance(text, str) or not text.strip() or len(text) > limit:
        raise ValueError(f"Enter 1–{limit} readable characters.")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if "\x00" in normalized:
        raise ValueError("Binary data is not readable document text.")
    result = asdict(classify_text(normalized, full_document=full_document))
    # Only explicitly labelled reference/date candidates. Never infer party,
    # currency or transaction direction, and never turn OCR text into posting.
    refs = re.findall(r"(?im)^\s*(?:invoice|bill)\s*(?:no\.?|number|#)\s*[:#]?\s*([A-Za-z0-9][A-Za-z0-9._/-]{0,59})\s*$", normalized)
    dates = re.findall(r"(?im)^\s*(?:invoice date|bill date|date)\s*[:#]?\s*(\d{4}-\d{2}-\d{2})\s*$", normalized)
    kind = suggested_type(result) if selected_kind is None or selected_kind=="" else selected_kind
    if kind not in catalog():
        raise ValueError("Choose a supported document type.")
    return {"classification": result,
            "suggested_type": kind, "type_selected_by_operator": bool(selected_kind), "review_catalog": catalog(),
            "field_candidates": review_fields(normalized, kind),
            "field_review_notes": invoice_review_notes(normalized) if kind in INVOICE_KINDS else {},
            "printed_fields": printed_review_fields(normalized, kind),
            "row_candidates": suggest_rows(normalized, kind),
            "text_digest": hashlib.sha256(normalized.encode("utf-8")).hexdigest(),
            "reference_candidates": sorted(set(refs))[:10],
            "date_candidates": sorted(set(dates))[:10],
            "review_required": True, "posting_enabled": False}

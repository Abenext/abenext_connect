"""Bounded private diagnostic draft validation, no provider posting."""
import base64
import binascii
import hashlib
import json
from pathlib import PurePath

from abenext_connect.files.integrity import safe_name
from .document_types import CATALOG, INVOICE_KINDS

MAX_FILE = 5 * 1024 * 1024
MAX_ROWS = 200
MAX_PAYLOAD = 512 * 1024
MIME_TYPES = {".pdf": "application/pdf", ".png": "image/png",
              ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
              ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
              ".xls": "application/vnd.ms-excel", ".csv": "text/csv"}
SPREADSHEET_MIME = {MIME_TYPES[ext]: ext for ext in (".xlsx", ".xls", ".csv")}
DEFAULT_KIND = "Other Documents"


def validate_original(filename, encoded):
    filename = safe_name(filename)
    suffix = PurePath(filename).suffix.lower()
    if suffix not in MIME_TYPES:
        raise ValueError("Supported files: PDF, JPG, JPEG, PNG, XLSX, XLS and CSV")
    if not isinstance(encoded, str) or len(encoded) > ((MAX_FILE + 2) // 3) * 4:
        raise ValueError("Maximum original size is 5 MiB")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid encoded document") from exc
    if not raw or len(raw) > MAX_FILE:
        raise ValueError("Maximum original size is 5 MiB")
    signatures = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n",
                  ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff",
                  ".xlsx": b"PK\x03\x04", ".xls": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"}
    if suffix == ".csv":
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeError as exc:
            raise ValueError("CSV must use UTF-8 encoding") from exc
        if not text.strip() or any(ord(c) < 32 and c not in "\t\r\n" for c in text):
            raise ValueError("CSV contains invalid text")
    elif not raw.startswith(signatures[suffix]):
        raise ValueError("Filename and document signature do not match")
    return filename, MIME_TYPES[suffix], raw, hashlib.sha256(raw).hexdigest()


def draft_key(configuration, configuration_revision, digest):
    return hashlib.sha256(json.dumps(
        [configuration, configuration_revision, digest],
        ensure_ascii=False, separators=(",", ":")
    ).encode()).hexdigest()


def _value(value):
    if not isinstance(value, str) or len(value) > 256 or any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise ValueError("Review values must be text up to 256 characters")
    return value.strip()


def normalize_review(kind, values, rows):
    if kind not in CATALOG:
        raise ValueError("Unknown document type")
    header, columns, _ = CATALOG[kind]
    if not isinstance(values, dict) or set(values) != set(header):
        raise ValueError("Document fields do not match selected type")
    if not isinstance(rows, list) or len(rows) > MAX_ROWS:
        raise ValueError("Maximum 200 review rows")
    clean = []
    for row in rows:
        # Preserve historical invoice row shape for immutable approval hashes.
        legacy = kind in INVOICE_KINDS and isinstance(row, dict) and set(row) == set(columns) - {"QuickBooks Account"}
        if not isinstance(row, dict) or (set(row) != set(columns) and not legacy):
            raise ValueError("Row fields do not match selected type")
        item = {key: _value(row[key]) for key in columns if key in row}
        if any(item.values()):
            clean.append(item)
    payload = {"kind": kind, "fields": {key: _value(values[key]) for key in header}, "rows": clean}
    if len(json.dumps(payload, ensure_ascii=False).encode()) > MAX_PAYLOAD:
        raise ValueError("Review data exceeds size limit")
    return payload


def empty_review(kind=DEFAULT_KIND):
    return normalize_review(kind, {key: "" for key in CATALOG[kind][0]}, [])


def require_revision(actual, expected):
    if type(expected) is not int or expected < 0 or actual != expected:
        raise ValueError("Draft changed. Reopen it before saving.")


def carry_ocr_evidence(state, encoded, source_digest, current_revision, next_revision):
    """Carry completed extraction only for the same immutable original.

    The review revision is a worker fence, not a new version of the file.
    Retain the original extraction revision for provenance. Never promote
    incomplete, stale or unscreened results to a saved review.
    """
    cleared = {"ocr_status": "Not run", "ocr_token": "", "ocr_started": "", "ocr_result": "", "ocr_auto_attempts": 0}
    if state == "Screening rejected":
        return {**cleared, "ocr_status": state}
    if state not in ("Suggestions ready", "No readable text") or not isinstance(encoded, str) or len(encoded.encode()) > MAX_PAYLOAD:
        return cleared
    if type(current_revision) is not int or type(next_revision) is not int or next_revision not in (current_revision, current_revision + 1):
        return cleared
    try:
        data = json.loads(encoded)
        if (not isinstance(data, dict) or type(data.get("revision")) is not int
                or data["revision"] != current_revision or data.get("source_digest") != source_digest
                or data.get("screening") != "No threat reported by local scanner"
                or (state == "Suggestions ready" and not isinstance(data.get("review"), dict))
                or (state == "No readable text" and data.get("review") is not None)):
            return cleared
        extraction_revision = data.get("extraction_revision", current_revision)
        if type(extraction_revision) is not int or not 0 <= extraction_revision <= current_revision:
            return cleared
        data["extraction_revision"] = extraction_revision
        data["revision"] = next_revision
        retained = json.dumps(data, ensure_ascii=False)
        if len(retained.encode()) > MAX_PAYLOAD:
            return cleared
    except (TypeError, ValueError, UnicodeError):
        return cleared
    return {**cleared, "ocr_status": state, "ocr_result": retained}

MAX_AUTO_OCR_ATTEMPTS = 2


def expired_ocr_state(state, attempts, revision, review_status, recycled, same_configuration):
    """Only a previously admitted automatic, unchanged draft may retry once."""
    if state not in ("Queued", "Processing"):
        return state
    if not same_configuration:
        return "Draft changed; rerun OCR"
    if (type(attempts) is int and 0 < attempts < MAX_AUTO_OCR_ATTEMPTS
            and revision == 0 and review_status == "Draft" and not recycled):
        return "Waiting for OCR"
    return "Expired; retry"

def require_ocr_review_state(state, ready=False):
    """Do not invalidate an active OCR job by changing the review revision."""
    if state in ("Waiting for OCR", "Queued", "Processing"):
        raise ValueError("Wait for automatic OCR to finish before saving or submitting.")
    if ready and state == "Screening rejected":
        raise ValueError("Screening rejected this original. It cannot be submitted for approval.")


def initial_ocr_review(saved, status, revision, recycled, source_digest, evidence):
    """Build a draft, never an approval, from complete screened OCR of a blank upload."""
    if (status != "Draft" or type(revision) is not int or revision != 0 or recycled
            or not isinstance(evidence, dict)):
        return None
    try:
        if json.loads(saved) != empty_review():
            return None
        if (evidence.get("revision") != revision or evidence.get("source_digest") != source_digest
                or evidence.get("screening") != "No threat reported by local scanner"
                or evidence.get("preview_only") is not False
                or evidence.get("all_pages_readable") is not True
                or type(evidence.get("page_count")) is not int
                or not 1 <= evidence["page_count"] <= 12
                or evidence.get("processed_pages") != evidence["page_count"]):
            return None
        review = evidence["review"]
        kind = review["suggested_type"]
        fields, columns, _ = CATALOG[kind]
        candidates = review["field_candidates"]
        rows = review["row_candidates"]["rows"]
        # The OCR pipeline supplies suggestions, not provider IDs.
        if not isinstance(candidates, dict) or not set(candidates) <= set(fields):
            return None
        if candidates.get("Party") or any(row.get(key) for row in rows
                for key in ("QuickBooks Account", "QuickBooks Item/Account", "Linked Transaction", "Match Status")):
            return None
        clean = normalize_review(kind, {key: candidates.get(key, "") for key in fields}, rows)
        if not any(clean["fields"].values()) and not clean["rows"]:
            return None
        return clean
    except (TypeError, ValueError, KeyError, AttributeError):
        return None


def is_initial_ocr_saved(status, revision, source_digest, encoded):
    """Only the first automatically populated revision may receive initial mapping suggestions."""
    if status != "Draft" or type(revision) is not int or revision != 1:
        return False
    try:
        data = json.loads(encoded)
        return (data.get("auto_saved_revision") == revision and data.get("revision") == revision
                and data.get("extraction_revision") == 0 and data.get("source_digest") == source_digest
                and data.get("preview_only") is False
                and data.get("screening") == "No threat reported by local scanner")
    except (TypeError, ValueError, AttributeError):
        return False


def invoice_ready_issues(payload):
    """Drafts may be incomplete; invoice approval requires explicit inputs."""
    kind = payload["kind"]
    if kind not in ("Sales Invoice", "Vendor Bill", "Invoice (direction unverified)"):
        return []
    fields = payload["fields"]
    issues = []
    if kind == "Invoice (direction unverified)":
        issues.append("Confirm Sales Invoice or Vendor Bill")
    for key in ("Party", "Reference", "Date", "Currency", "Tax", "Total"):
        if not fields.get(key, "").strip():
            issues.append("Confirm " + key)
    if not payload["rows"]:
        issues.append("Enter invoice lines")
    return issues


def require_invoice_ready(payload):
    issues = invoice_ready_issues(payload)
    if issues:
        raise ValueError("Invoice needs review: " + "; ".join(issues) + ".")

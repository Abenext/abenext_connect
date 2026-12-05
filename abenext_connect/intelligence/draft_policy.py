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
              ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
DEFAULT_KIND = "Other Documents"


def validate_original(filename, encoded):
    filename = safe_name(filename)
    suffix = PurePath(filename).suffix.lower()
    if suffix not in MIME_TYPES:
        raise ValueError("Only PDF, PNG and JPEG are supported")
    if not isinstance(encoded, str) or len(encoded) > ((MAX_FILE + 2) // 3) * 4:
        raise ValueError("Maximum original size is 5 MiB")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Invalid encoded document") from exc
    if not raw or len(raw) > MAX_FILE:
        raise ValueError("Maximum original size is 5 MiB")
    signatures = {".pdf": b"%PDF-", ".png": b"\x89PNG\r\n\x1a\n",
                  ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff"}
    if not raw.startswith(signatures[suffix]):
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

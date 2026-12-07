"""Administrator-only private accounting draft storage.

Test storage deliberately bounded to 5 MiB/document and 20 originals per site.
No public file URL, arbitrary file paths, upload of executable formats,
automatic OCR processing or posting. Signature checks are not malware scanning.
Use only authorized trusted test documents. All mutating calls are POST.
"""
import base64
import json
from io import BytesIO
from zipfile import ZipFile, ZIP_STORED

import frappe
from werkzeug.wrappers import Response
from werkzeug.http import dump_options_header

from abenext_connect.finance import desktop_probe as probe
from . import draft_policy as policy
from abenext_connect.files import storage_api as storage
from .document_types import catalog
from .review import review_text

DOCTYPE = "Abenext Connect Document Draft"
MAX_DOCUMENTS = 20


def _guard():
    probe._admin()


def _config(name):
    _guard()
    doc = frappe.get_doc(probe.DOCTYPE, name)
    doc.check_permission("read")
    return doc


def _doc(name, include_recycled=False):
    _guard()
    if not isinstance(name, str) or not probe._valid(name, 64):
        frappe.throw("Invalid document reference.", frappe.ValidationError)
    doc = frappe.get_doc(DOCTYPE, name)
    if doc.get("library_recycled_at") and not include_recycled:
        frappe.throw("Document is in the recycle bin. Restore it first.", frappe.ValidationError)
    return doc


def _view(doc):
    return {"name": doc.name, "configuration": doc.configuration,
            "configuration_revision": doc.configuration_revision,
            "original_name": doc.original_name, "library_name": doc.get("library_name") or doc.original_name, "media_type": doc.media_type,
            "size": doc.byte_count, "digest": doc.content_digest,
            "revision": int(doc.review_revision or 0), "status": doc.review_status,
            "library_folder": doc.get("library_folder") or "",
            "review": json.loads(doc.review_payload), "catalog": catalog()}


def _validate(fn, *args):
    try:
        return fn(*args)
    except (TypeError, ValueError) as exc:
        frappe.throw(str(exc), frappe.ValidationError)


@frappe.whitelist(methods=["GET"])
def list_documents(configuration, folder=None):
    cfg = _config(configuration)
    filters = {"configuration": cfg.name, "library_recycled_at": ["is", "not set"]}
    if folder is not None:
        from .folder_api import require_folder
        require_folder(cfg.name, folder)
        filters["library_folder"] = folder if folder else ["is", "not set"]
    return frappe.get_all(DOCTYPE, filters=filters,
                          fields=["name", "original_name", "library_name", "document_type", "review_status", "modified", "byte_count", "media_type", "ocr_status", "library_folder", "owner", "creation", "review_revision"],
                          order_by="modified desc", limit_page_length=100)


@frappe.whitelist(methods=["POST"])
def upload(configuration, filename, content_base64, confirmation, folder=""):
    cfg = _config(configuration)
    if confirmation != "AUTHORIZED_TEST_DOCUMENT":
        frappe.throw("Confirm authorized test file before uploading.", frappe.ValidationError)
    name, mime, raw, digest = _validate(policy.validate_original, filename, content_base64)
    with probe._lock():
        from .folder_api import require_folder
        require_folder(cfg.name, folder)
        key = policy.draft_key(cfg.name, str(cfg.modified), digest)
        created = not frappe.db.exists(DOCTYPE, key)
        doc = persist_original(cfg, name, mime, raw, digest, folder=folder)
        if created and frappe.conf.get("abenext_connect_ocr_worker_enabled") is True and frappe.conf.get("abenext_connect_full_ocr_verified") is True:
            # The upload confirmation explicitly authorizes screened local extraction.
            frappe.db.set_value(DOCTYPE, doc.name, "ocr_status", "Waiting for OCR", update_modified=False)
            doc.ocr_status = "Waiting for OCR"
        frappe.db.commit()
        result = {**_view(doc), "created": created, "ocr_status": doc.ocr_status or "Not run"}
    if result["ocr_status"] == "Waiting for OCR":
        # A durable waiting state survives browser closure and queue outages.
        # The scheduler retries admission; no original bytes enter job arguments.
        try:
            from .ocr_jobs import tick
            tick()
        except Exception:
            pass
    return result


def persist_original(cfg, name, mime, raw, digest, folder=""):
    """Internal shared import path; caller holds lock and commits."""
    revision = str(cfg.modified)
    key = policy.draft_key(cfg.name, revision, digest)
    if str(frappe.db.get_value(probe.DOCTYPE, cfg.name, "modified")) != revision:
        frappe.throw("Company configuration changed. Reload first.", frappe.ValidationError)
    if frappe.db.exists(DOCTYPE, key):
        existing=frappe.get_doc(DOCTYPE,key)
        if existing.get("library_recycled_at"):
            frappe.throw("Document is in the recycle bin. Restore it first.", frappe.ValidationError)
        if existing.configuration!=cfg.name or existing.configuration_revision!=revision:
            frappe.throw("Stored original scope differs.",frappe.PermissionError)
        _,stored_mime,stored_raw,stored_digest=_validate(storage.read_original,existing)
        if stored_mime!=mime or stored_digest!=digest or stored_raw!=raw:
            frappe.throw("Stored original differs; retain evidence and investigate.",frappe.ValidationError)
        return existing
    original = storage.prepare_original(cfg, key, raw, digest)
    if original is None:
        if frappe.db.count(DOCTYPE, {"storage_customer": ["is", "not set"]}) >= MAX_DOCUMENTS:
            frappe.throw("Diagnostic storage limit reached. Configure verified customer storage.", frappe.ValidationError)
        original = {"original_base64": base64.b64encode(raw).decode("ascii")}
    doc = frappe.get_doc({"doctype": DOCTYPE, "name": key, "configuration": cfg.name,
          "configuration_revision": revision, "original_name": name,
          "media_type": mime, "byte_count": len(raw), "content_digest": digest,
          **original,
          "library_folder": folder or None,
          "document_type": policy.DEFAULT_KIND, "review_status": "Draft",
          "review_revision": 0, "review_payload": json.dumps(policy.empty_review())})
    doc.insert(ignore_permissions=True, set_name=key)
    from .history_api import record
    record(doc, "Uploaded", name)
    return doc


@frappe.whitelist(methods=["GET"])
def open_document(name):
    return _view(_doc(name))


@frappe.whitelist(methods=["GET"])
def original(name):
    doc = _doc(name)
    return _original_response(doc)


def _original_response(doc):
    # Reverify stored content on retrieval; no filesystem or provider access.
    filename, mime, raw, digest = _validate(storage.read_original, doc)
    return Response(raw, content_type=mime, headers={
        "Content-Disposition": dump_options_header("attachment", {"filename": filename}),
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })


@frappe.whitelist(methods=["POST"])
def suggest(name, text, selected_kind=None):
    doc = _doc(name)
    # No original parser invoked in the web worker. Explicitly provided text
    # is processed by the existing review pipeline, never saved automatically.
    result = _validate(review_text, text, selected_kind)
    result["name"] = doc.name
    return result


@frappe.whitelist(methods=["POST"])
def save(name, expected_revision, kind, values, rows, ready=False):
    _guard()
    if type(ready) is not bool:
        frappe.throw("Invalid review state.", frappe.ValidationError)
    payload = _validate(policy.normalize_review, kind, values, rows)
    with probe._lock():
        doc = _doc(name)
        _validate(policy.require_revision, int(doc.review_revision or 0), expected_revision)
        if doc.review_status in ("Pending Approval", "Approved for review"):
            frappe.throw("Submitted or approved review is locked.", frappe.ValidationError)
        if str(frappe.db.get_value(probe.DOCTYPE, doc.configuration, "modified")) != doc.configuration_revision:
            frappe.throw("Company configuration changed. Upload a new scoped draft.", frappe.ValidationError)
        _validate(policy.require_ocr_review_state, doc.ocr_status, ready)
        if ready:
            _validate(policy.require_invoice_ready, payload)
        if ready and not (any(payload["fields"].values()) or payload["rows"]):
            frappe.throw("Enter review data before marking ready.", frappe.ValidationError)
        from .history_api import record
        record(doc, "Review version", "Previous saved review (recorded at next save)", doc.review_payload)
        record(doc, "Review version", "Marked ready for review" if ready else "Saved draft", json.dumps(payload, ensure_ascii=False), expected_revision+1)
        # Preserve completed screened OCR of the same original across review saves.
        # Active OCR is blocked above; completed evidence is carried forward.
        ocr_evidence = policy.carry_ocr_evidence(doc.ocr_status, doc.ocr_result, doc.content_digest,
                                                 expected_revision, expected_revision + 1)
        # Ready for review is not approval; no accounting side effect.
        frappe.db.set_value(DOCTYPE, doc.name, {
            "document_type": kind, "review_payload": json.dumps(payload, ensure_ascii=False),
            "review_revision": expected_revision + 1,
            **ocr_evidence,
            "review_status": "Ready for review" if ready else "Draft"})
        frappe.db.commit()
        return _view(_doc(name))


@frappe.whitelist(methods=["POST"])
def remove_draft(name, expected_revision, confirmation):
    _guard()
    if confirmation != "DELETE_TEST_DRAFT":
        frappe.throw("Confirm removal of the private test copy.", frappe.ValidationError)
    with probe._lock():
        doc = _doc(name)
        _validate(policy.require_revision, int(doc.review_revision or 0), expected_revision)
        if doc.get("storage_customer") or doc.get("storage_company"):
            frappe.throw("Permanent originals are retained; deletion requires a separate retention policy.", frappe.ValidationError)
        if frappe.db.exists("Abenext Connect Accounting Review", {"draft":doc.name}):
            frappe.throw("Review history must be retained.", frappe.ValidationError)
        frappe.delete_doc(DOCTYPE, doc.name, ignore_permissions=True)
        frappe.db.commit()
    return {"removed": True}

@frappe.whitelist(methods=["POST"])
def download_archive(configuration, names, folder=""):
    """Bounded private ZIP of selected originals; no folder recursion or writes."""
    from .folder_api import require_folder
    from .folder_policy import archive_entry_name

    cfg = _config(configuration)
    if not isinstance(names, list) or not 1 <= len(names) <= 10 or any(
        not isinstance(name, str) or not probe._valid(name, 64) for name in names
    ) or len(set(names)) != len(names):
        frappe.throw("Select 1–10 different files.", frappe.ValidationError)
    require_folder(cfg.name, folder)
    output = BytesIO()
    total = 0
    with ZipFile(output, "w", compression=ZIP_STORED) as archive:
        for index, name in enumerate(names, 1):
            doc = _doc(name)
            if doc.configuration != cfg.name or (doc.library_folder or "") != folder:
                frappe.throw("Document is outside the selected folder.", frappe.PermissionError)
            filename, _, raw, _ = _validate(storage.read_original, doc)
            total += len(raw)
            if total > 25 * 1024 * 1024:
                frappe.throw("Selected files exceed 25 MiB.", frappe.ValidationError)
            archive.writestr(_validate(archive_entry_name, index, doc.get("library_name") or filename), raw)
    return Response(output.getvalue(), content_type="application/zip", headers={
        "Content-Disposition": 'attachment; filename="documents.zip"',
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    })

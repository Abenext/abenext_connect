"""Explicit Administrator-triggered background OCR for trusted test originals.

No untrusted public uploads, no external AI, no auto-approval. A job token
and draft revision fence stale workers. Queue one current job per site.
Never include originals or extracted text in job arguments or error logs.
"""
import json
import secrets
import time

import frappe

from abenext_connect.finance import desktop_probe as probe
from . import draft_api as drafts
from . import draft_policy as policy
from abenext_connect.files import storage_api as storage
from .local_extract import extract_preview
from .ocr_sandbox import sandbox_runner, ScreeningRejected
from .full_extract import extract_full, scan_original

JOB_TTL = 900


def _set(name, values):
    frappe.db.set_value(drafts.DOCTYPE, name, values, update_modified=False)


def _fresh(doc, token, revision):
    return (doc.ocr_token == token and int(doc.review_revision or 0) == revision
            and str(frappe.db.get_value(probe.DOCTYPE, doc.configuration, "modified")) == doc.configuration_revision)


def _recent(doc):
    try:
        return 0 <= time.time() - float(doc.ocr_started or 0) < JOB_TTL
    except (TypeError, ValueError):
        return False


@frappe.whitelist(methods=["POST"])
def start(name, expected_revision, language="eng", confirmation=None, mode="preview"):
    drafts._guard()
    if confirmation != "TRUSTED_LOCAL_OCR_TEST" or language not in ("eng", "eng+urd"):
        frappe.throw("Confirm authorized local OCR test and supported language.", frappe.ValidationError)
    if mode not in ("preview","full"):
        frappe.throw("Invalid OCR mode.",frappe.ValidationError)
    if frappe.conf.get("abenext_connect_full_ocr_verified") is not True:
        frappe.throw("Full-document scanner and worker are not verified.",frappe.ValidationError)
    # Infrastructure opt-in is not a customer setting or commercial license.
    # Operator must first smoke-test the sandbox on the actual worker.
    if frappe.conf.get("abenext_connect_ocr_worker_enabled") is not True:
        frappe.throw("Isolated OCR worker is not enabled by the server operator.", frappe.ValidationError)
    with probe._lock():
        doc = drafts._doc(name)
        drafts._validate(policy.require_revision, int(doc.review_revision or 0), expected_revision)
        if doc.review_status in ("Pending Approval", "Approved for review"):
            frappe.throw("Submitted or approved review is locked.", frappe.ValidationError)
        if str(frappe.db.get_value(probe.DOCTYPE, doc.configuration, "modified")) != doc.configuration_revision:
            frappe.throw("Company configuration changed.", frappe.ValidationError)
        pending = frappe.get_all(drafts.DOCTYPE, filters={"ocr_status": ["in", ["Queued","Processing"]]},
                                 fields=["ocr_started"], limit_page_length=20)
        if any(_recent(row) for row in pending):
            frappe.throw("Another OCR test is active.", frappe.ValidationError)
        token = secrets.token_hex(32)
        _set(name, {"ocr_token": token, "ocr_started": str(time.time()),
                    "ocr_status": "Queued", "ocr_result": ""})
        frappe.db.commit()
    try:
        frappe.enqueue("abenext_connect.intelligence.ocr_jobs.run_job", queue="long",
                       timeout=720 if mode=="full" else 360, draft_name=name, token=token,
                       revision=expected_revision, language=language, mode=mode)
    except Exception:
        with probe._lock():
            doc = frappe.get_doc(drafts.DOCTYPE, name)
            if doc.ocr_token == token and doc.ocr_status == "Queued":
                _set(name, {"ocr_status":"Failed", "ocr_token":""})
                frappe.db.commit()
        frappe.throw("OCR queue unavailable.", frappe.ValidationError)
    return {"status": "Queued"}


def run_job(draft_name, token, revision, language, mode="preview"):
    # Internal worker only. No whitelist.
    if not frappe.conf.get("abenext_connect_ocr_worker_enabled") is True:
        return
    with probe._lock():
        if not frappe.db.exists(drafts.DOCTYPE, draft_name):
            return
        doc = frappe.get_doc(drafts.DOCTYPE, draft_name)
        if not _fresh(doc, token, revision) or doc.ocr_status != "Queued" or not _recent(doc):
            return
        _set(doc.name, {"ocr_status":"Processing"})
        frappe.db.commit()
    try:
        _, mime, raw, digest = storage.read_original(doc)
        if mode=="full":
            if frappe.conf.get("abenext_connect_full_ocr_verified") is not True:
                raise ValueError("Full processing disabled")
            result=extract_full(raw,language=language,runner=sandbox_runner)
        elif mode=="preview":
            if frappe.conf.get("abenext_connect_full_ocr_verified") is not True:
                raise ValueError("Scanner not verified")
            scan_original(raw,runner=sandbox_runner)
            result=extract_preview(raw,language=language,runner=sandbox_runner)
        else:raise ValueError("Invalid OCR mode")
        review = result["review"]
        if review:
            # Persist only structured suggestions, not raw OCR text.
            review.pop("review_catalog", None)
        payload = {"mode": result["mode"], "preview_only": result["preview_only"],
                   "pdf_page_limit": result["pdf_page_limit"], "revision": revision,
                   "source_digest": digest, "review": review,"screening":"No threat reported by local scanner"}
        if mode=="full":
            payload.update({k:result[k] for k in ("page_count","processed_pages","pages","screening","all_pages_readable")})
        encoded = json.dumps(payload, ensure_ascii=False)
        if len(encoded.encode()) > policy.MAX_PAYLOAD:
            raise ValueError("OCR result exceeds limit")
        status = "Suggestions ready" if review else "No readable text"
    except ScreeningRejected:
        status, encoded = "Screening rejected", ""
    except Exception:
        status, encoded = "Failed", ""
    with probe._lock():
        if not frappe.db.exists(drafts.DOCTYPE, draft_name):
            return
        current = frappe.get_doc(drafts.DOCTYPE, draft_name)
        if not _fresh(current, token, revision) or current.ocr_status != "Processing" or not _recent(current):
            return
        _set(current.name, {"ocr_status":status, "ocr_result":encoded, "ocr_token":""})
        frappe.db.commit()


@frappe.whitelist(methods=["GET"])
def status(name):
    doc = drafts._doc(name)
    state = doc.ocr_status or "Not run"
    if state in ("Queued", "Processing") and not _recent(doc):
        state = "Expired; retry"
    payload = json.loads(doc.ocr_result) if doc.ocr_result else None
    if payload and (payload["revision"] != int(doc.review_revision or 0)
                    or payload["source_digest"] != doc.content_digest
                    or str(frappe.db.get_value(probe.DOCTYPE, doc.configuration, "modified")) != doc.configuration_revision):
        state, payload = "Draft changed; rerun OCR", None
    return {"status":state, "result":payload,
            "worker_enabled":frappe.conf.get("abenext_connect_ocr_worker_enabled") is True,
            "full_enabled":frappe.conf.get("abenext_connect_full_ocr_verified") is True}

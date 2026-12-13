"""Screened background OCR for authorized originals and explicit retries.

No untrusted public uploads, no external AI, no auto-approval. A job token
and draft revision fence stale workers. Queue one current job per site.
Never include originals or extracted text in job arguments or error logs.
"""
import base64
import json
import secrets
import tempfile
import time
from pathlib import Path

import frappe

from abenext_connect.finance import desktop_probe as probe
from abenext_connect.licensing_v2 import guard
from . import draft_api as drafts
from . import draft_policy as policy
from abenext_connect.files import storage_api as storage
from .local_extract import extract_preview
from .ocr_sandbox import sandbox_runner, ScreeningRejected
from .full_extract import extract_full, scan_original

JOB_TTL = 900


def _licensed(doc):
    # Local OCR has no external meter. Verify exact mapped company when
    # available; legacy administrator-only drafts stay site-scoped.
    if not guard.allowed("connect.intelligence") or not guard.allowed("connect.documents"):
        return False
    from abenext_connect import customer_api as c
    name=c.rules.key("company",doc.configuration)
    if not frappe.db.exists(c.COMPANY,name):
        return not doc.get("storage_customer") and not doc.get("storage_company")
    try:
        company=c._active(c._get(c.COMPANY,name))
        if company.configuration!=doc.configuration:return False
        if doc.get("storage_customer") and doc.storage_customer!=company.customer:return False
        if doc.get("storage_company") and doc.storage_company!=company.name:return False
        return all(guard.scoped_available(k,company.customer,company.name)
                   for k in ("connect.intelligence","connect.documents"))
    except Exception:return False


def _set(name, values):
    frappe.db.set_value(drafts.DOCTYPE, name, values, update_modified=False)


def _fresh(doc, token, revision):
    return (not doc.get("library_recycled_at") and doc.review_status not in ("Pending Approval", "Approved for review")
            and doc.ocr_token == token and int(doc.review_revision or 0) == revision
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
    return _start(name, expected_revision, language, mode)


def _start(name, expected_revision, language, mode, automatic=False):
    """Internal queue entry; automatic callers may process only authorized waiting drafts."""
    with probe._lock():
        if automatic and not frappe.db.exists(drafts.DOCTYPE, name):
            return {"status": "Skipped"}
        doc = frappe.get_doc(drafts.DOCTYPE, name) if automatic else drafts._doc(name)
        if not _licensed(doc):
            if automatic:return {"status":"Licence unavailable"}
            frappe.throw("OCR entitlement required.",frappe.PermissionError)
        if automatic and (doc.ocr_status != "Waiting for OCR" or doc.review_status != "Draft"
                          or doc.get("library_recycled_at") or int(doc.review_revision or 0) != 0):
            return {"status": "Skipped"}
        if (frappe.conf.get("abenext_connect_ocr_worker_enabled") is not True
                or frappe.conf.get("abenext_connect_full_ocr_verified") is not True):
            if automatic:
                return {"status": "Worker disabled"}
            frappe.throw("Verified OCR worker disabled.", frappe.ValidationError)
        drafts._validate(policy.require_revision, int(doc.review_revision or 0), expected_revision)
        if doc.review_status in ("Pending Approval", "Approved for review"):
            frappe.throw("Submitted or approved review is locked.", frappe.ValidationError)
        if str(frappe.db.get_value(probe.DOCTYPE, doc.configuration, "modified")) != doc.configuration_revision:
            if automatic:
                _set(name, {"ocr_status": "Draft changed; rerun OCR", "ocr_token": "", "ocr_started": ""})
                frappe.db.commit()
                return {"status": "Skipped"}
            frappe.throw("Company configuration changed.", frappe.ValidationError)
        pending = frappe.get_all(drafts.DOCTYPE, filters={"ocr_status": ["in", ["Queued","Processing"]]},
                                 fields=["ocr_started"], limit_page_length=20)
        if any(_recent(row) for row in pending):
            if automatic:
                return {"status": "Busy"}
            frappe.throw("Another OCR test is active.", frappe.ValidationError)
        previous_attempts = int(doc.ocr_auto_attempts or 0)
        if automatic and previous_attempts >= policy.MAX_AUTO_OCR_ATTEMPTS:
            _set(name, {"ocr_status": "Expired; retry", "ocr_token": "", "ocr_started": ""})
            frappe.db.commit()
            return {"status": "Skipped"}
        token = secrets.token_hex(32)
        _set(name, {"ocr_token": token, "ocr_started": str(time.time()),
                    "ocr_status": "Queued", "ocr_result": "",
                    "ocr_auto_attempts": previous_attempts + 1 if automatic else 0})
        frappe.db.commit()
    try:
        frappe.enqueue("abenext_connect.intelligence.ocr_jobs.run_job", queue="long",
                       timeout=720 if mode=="full" else 360, draft_name=name, token=token,
                       revision=expected_revision, language=language, mode=mode)
    except Exception:
        with probe._lock():
            if frappe.db.exists(drafts.DOCTYPE, name):
                doc = frappe.get_doc(drafts.DOCTYPE, name)
                if doc.ocr_token == token and doc.ocr_status == "Queued":
                    _set(name, {"ocr_status": "Waiting for OCR" if automatic else "Failed", "ocr_token": "", "ocr_started": "",
                                "ocr_auto_attempts": previous_attempts if automatic else 0})
                    frappe.db.commit()
        if automatic:
            return {"status": "Queue unavailable"}
        frappe.throw("OCR queue unavailable.", frappe.ValidationError)
    return {"status": "Queued"}


def _recover_expired():
    """Fence expired workers before admitting another job; never retry rejected files."""
    with probe._lock():
        pending = frappe.get_all(drafts.DOCTYPE, filters={"ocr_status": ["in", ["Queued", "Processing"]]},
                                 fields=["name"], order_by="creation asc, name asc", limit_page_length=50)
        changed = False
        for row in pending:
            doc = frappe.get_doc(drafts.DOCTYPE, row.name)
            if doc.ocr_status not in ("Queued", "Processing") or _recent(doc):
                continue
            same = str(frappe.db.get_value(probe.DOCTYPE, doc.configuration, "modified")) == doc.configuration_revision
            state = policy.expired_ocr_state(doc.ocr_status, int(doc.ocr_auto_attempts or 0),
                    int(doc.review_revision or 0), doc.review_status, bool(doc.get("library_recycled_at")), same)
            _set(doc.name, {"ocr_status": state, "ocr_token": "", "ocr_started": "", "ocr_result": ""})
            changed = True
        if changed:
            frappe.db.commit()


def tick():
    """Resume explicitly authorized uploads, at most one job per tick."""
    from abenext_connect.licensing_v2.guard import allowed
    if not allowed("connect.intelligence"):return
    if (frappe.conf.get("abenext_connect_ocr_worker_enabled") is not True
            or frappe.conf.get("abenext_connect_full_ocr_verified") is not True):
        return
    _recover_expired()
    waiting = frappe.get_all(drafts.DOCTYPE, filters={"ocr_status": "Waiting for OCR",
        "review_status": "Draft", "review_revision": 0, "library_recycled_at": ["is", "not set"]},
        fields=["name"], order_by="creation asc, name asc", limit_page_length=20)
    for row in waiting:
        if _start(row.name, 0, "eng", "full", automatic=True)["status"] in ("Queued", "Busy", "Worker disabled", "Queue unavailable"):
            return


def run_job(draft_name, token, revision, language, mode="preview"):
    # Internal worker only. No whitelist.
    from abenext_connect.licensing_v2.guard import allowed
    if not allowed("connect.intelligence"):return
    if not frappe.conf.get("abenext_connect_ocr_worker_enabled") is True:
        return
    with probe._lock():
        if not frappe.db.exists(drafts.DOCTYPE, draft_name):
            return
        doc = frappe.get_doc(drafts.DOCTYPE, draft_name)
        if not _fresh(doc, token, revision) or doc.ocr_status != "Queued" or not _recent(doc):
            return
        if not _licensed(doc):return
        _set(doc.name, {"ocr_status":"Processing", "ocr_started": str(time.time())})
        frappe.db.commit()
    try:
        _, mime, raw, digest = storage.read_original(doc)
        spreadsheet_format = policy.SPREADSHEET_MIME.get(mime)
        if spreadsheet_format:
            mode = "full"  # Spreadsheet previews also read all bounded sheets.
        if mode=="full":
            if frappe.conf.get("abenext_connect_full_ocr_verified") is not True:
                raise ValueError("Full processing disabled")
            result=extract_full(raw,language=language,runner=sandbox_runner,spreadsheet_format=spreadsheet_format)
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
            if "sheet_reviews" in result:
                payload["sheet_reviews"] = result["sheet_reviews"]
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
        if not _licensed(current):
            # Do not persist suggestions or auto-save a business revision after expiry.
            return
        values = {"ocr_status":status, "ocr_result":encoded, "ocr_token":""}
        # The original job token, configuration and revision are fenced above.
        # Save only a pristine upload; all reviewed data and approvals stay manual.
        if status == "Suggestions ready" and mode == "full":
            initial = policy.initial_ocr_review(current.review_payload, current.review_status,
                int(current.review_revision or 0), bool(current.get("library_recycled_at")),
                current.content_digest, payload)
            if initial is not None:
                saved = json.dumps(initial, ensure_ascii=False)
                carried = policy.carry_ocr_evidence(status, encoded, current.content_digest, revision, revision+1)
                if carried["ocr_result"]:
                    persisted = json.loads(carried["ocr_result"])
                    persisted["auto_saved_revision"] = revision+1
                    retained = json.dumps(persisted, ensure_ascii=False)
                    if len(retained.encode()) <= policy.MAX_PAYLOAD:
                        from .history_api import record
                        record(current, "Review version", "Previous blank upload", current.review_payload, revision)
                        record(current, "Review version", "Automatically saved unreviewed OCR suggestions", saved, revision+1)
                        values.update({"document_type": initial["kind"], "review_payload": saved,
                                       "review_revision": revision+1, "ocr_result": retained})
        _set(current.name, values)
        frappe.db.commit()


@frappe.whitelist(methods=["GET"])
def status(name):
    doc = drafts._doc(name)
    state = doc.ocr_status or "Not run"
    same = str(frappe.db.get_value(probe.DOCTYPE, doc.configuration, "modified")) == doc.configuration_revision
    if state in ("Queued", "Processing") and not _recent(doc):
        state = policy.expired_ocr_state(state, int(doc.ocr_auto_attempts or 0), int(doc.review_revision or 0),
                                         doc.review_status, bool(doc.get("library_recycled_at")), same)
    try:
        payload = json.loads(doc.ocr_result) if doc.ocr_result else None
        if payload is not None and (not isinstance(payload, dict) or payload.get("revision") != int(doc.review_revision or 0)
                        or payload.get("source_digest") != doc.content_digest or not same):
            state, payload = "Draft changed; rerun OCR", None
    except (TypeError, ValueError):
        state, payload = "Draft changed; rerun OCR", None
    return {"status":state, "result":payload,
            "worker_enabled":frappe.conf.get("abenext_connect_ocr_worker_enabled") is True,
            "full_enabled":frappe.conf.get("abenext_connect_full_ocr_verified") is True}


# Private, short-lived raster previews. PDF parsing stays in the long worker;
# never embed an active PDF or pass document bytes as queue arguments.
PREVIEW_TTL = 300
PREVIEW_MAX_BYTES = 5 * 1024 * 1024


def _preview_scope(doc, page):
    if doc.media_type != "application/pdf":
        raise ValueError("PDF preview requires a PDF document.")
    if doc.ocr_status not in ("Suggestions ready", "No readable text"):
        raise ValueError("Complete screened OCR before viewing PDF pages.")
    payload = json.loads(doc.ocr_result or "{}")
    revision = int(doc.review_revision or 0)
    if (payload.get("revision") != revision
            or payload.get("source_digest") != doc.content_digest
            or payload.get("screening") != "No threat reported by local scanner"
            or str(frappe.db.get_value(probe.DOCTYPE, doc.configuration, "modified")) != doc.configuration_revision):
        raise ValueError("Document changed. Rerun screened OCR before preview.")
    # Preview OCR does not reliably report the complete PDF page count.
    pages = 1 if payload.get("preview_only") is True else payload.get("page_count")
    if type(pages) is not int or not 1 <= pages <= 12 or type(page) is not int or not 1 <= page <= pages:
        raise ValueError("PDF preview page is outside the screened range.")
    key = "abenext_connect:ocr_page:" + doc.name + ":" + str(revision) + ":" + str(page)
    return key, pages


@frappe.whitelist(methods=["POST"])
def preview_page(name, page=1):
    doc = drafts._doc(name)
    if (frappe.conf.get("abenext_connect_ocr_worker_enabled") is not True
            or frappe.conf.get("abenext_connect_full_ocr_verified") is not True):
        frappe.throw("Verified OCR worker is required for PDF preview.", frappe.ValidationError)
    with probe._lock():
        doc.reload()
        key, pages = drafts._validate(_preview_scope, doc, page)
        cache = frappe.cache()
        cached = cache.get_value(key)
        if cached:
            return {k: v for k, v in {**cached, "pages": pages}.items() if k != "token"}
        token = secrets.token_hex(16)
        cache.set_value(key, {"status": "Queued", "token": token}, expires_in_sec=PREVIEW_TTL)
        try:
            frappe.enqueue("abenext_connect.intelligence.ocr_jobs.render_preview_page",
                           queue="long", timeout=90, draft_name=doc.name,
                           page=page, revision=int(doc.review_revision or 0), token=token)
        except Exception:
            cache.delete_value(key)
            frappe.throw("PDF preview queue unavailable.", frappe.ValidationError)
    return {"status": "Queued", "pages": pages}


def render_preview_page(draft_name, page, revision, token):
    if (frappe.conf.get("abenext_connect_ocr_worker_enabled") is not True
            or frappe.conf.get("abenext_connect_full_ocr_verified") is not True):
        return
    cache = frappe.cache()
    key = "abenext_connect:ocr_page:" + draft_name + ":" + str(revision) + ":" + str(page)
    cached = cache.get_value(key)
    if not cached or cached.get("token") != token or cached.get("status") != "Queued":
        return
    try:
        doc = frappe.get_doc(drafts.DOCTYPE, draft_name)
        current_key, _ = _preview_scope(doc, page)
        if current_key != key:
            return
        _, mime, raw, digest = storage.read_original(doc)
        if mime != "application/pdf" or digest != doc.content_digest:
            raise ValueError("Invalid original")
        with tempfile.TemporaryDirectory(prefix="connect-ocr-") as directory:
            root = Path(directory)
            source = root / "source.pdf"
            source.write_bytes(raw)
            prefix = root / "page"
            sandbox_runner("pdftoppm", ["-f", str(page), "-l", str(page),
                           "-scale-to", "1600", "-singlefile", "-png",
                           str(source), str(prefix)], directory)
            with prefix.with_suffix(".png").open("rb") as image:
                png = image.read(PREVIEW_MAX_BYTES + 1)
            if len(png) > PREVIEW_MAX_BYTES or not png.startswith(b"\x89PNG\r\n\x1a\n"):
                raise ValueError("Invalid or oversized page preview")
        # Recheck current authorization evidence and revision after rendering.
        doc.reload()
        current_key, _ = _preview_scope(doc, page)
        if current_key != key or doc.content_digest != digest:
            return
        result = {"status": "Ready", "image": base64.b64encode(png).decode("ascii")}
    except Exception:
        result = {"status": "Failed"}
    with probe._lock():
        cached = cache.get_value(key)
        if cached and cached.get("token") == token:
            cache.set_value(key, result, expires_in_sec=PREVIEW_TTL)

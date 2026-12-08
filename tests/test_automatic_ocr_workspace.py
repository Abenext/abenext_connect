import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "abenext_connect"


class AutomaticOCRWorkspaceTests(unittest.TestCase):
    def test_automatic_processing_controls(self):
        html = (ROOT / "www/connect-document-review.html").read_text()
        script = (ROOT / "public/connect/document-review.js").read_text()
        self.assertNotIn("doc-auto-ocr", html)
        self.assertNotIn("doc-auto-ocr", script)
        self.assertIn("await refreshOCR(true)", script)
        self.assertIn('if(autoStart&&pristine&&workerEnabled&&ocrState==="Not run")', script)
        self.assertIn("if(fresh.length)", script)
        self.assertIn(">Retry OCR</button>", html)

    def test_party_autofill_requires_direction_and_unchanged_draft(self):
        script = (ROOT / "public/connect/document-review.js").read_text()
        self.assertIn("if(customerIsOwn===vendorIsOwn)return", script)
        self.assertIn("if(exact.length!==1||result.more)return", script)
        self.assertIn("JSON.stringify(payload())!==appliedSnapshot", script)
        self.assertIn("await autoResolveInvoiceDirection()", script)

    def test_saved_party_name_lookup_keeps_original_identity(self):
        script = (ROOT / "public/connect/document-review.js").read_text()
        lookup = (ROOT / "intelligence/master_lookup.py").read_text()
        self.assertIn("exact_id:value", script)
        self.assertIn("r.exact&&r.list_id===value", script)
        self.assertIn("select.value=value", script)
        self.assertIn('record["list_id"]==exact_id', lookup)
        self.assertIn('r["id"]==exact_id', lookup)

    def test_statement_account_is_scoped_dropdown(self):
        html = (ROOT / "www/connect-document-review.html").read_text()
        script = (ROOT / "public/connect/document-review.js").read_text()
        self.assertIn('<select id="statement-account">', html)
        self.assertIn('rpc("accounts",{name,snapshot,kind}', script)
        self.assertIn("account.name,account.id", script)

    def test_upload_queues_durable_server_ocr(self):
        script = (ROOT / "public/connect/document-review.js").read_text()
        upload = (ROOT / "intelligence/draft_api.py").read_text()
        worker = (ROOT / "intelligence/ocr_jobs.py").read_text()
        hooks = (ROOT / "hooks.py").read_text()
        self.assertIn('"ocr_status", "Waiting for OCR"', upload)
        self.assertIn('"abenext_connect.intelligence.ocr_jobs.tick"', hooks)
        self.assertIn('automatic=True', worker)
        self.assertIn('["Waiting for OCR","Queued","Processing"].includes(ocrState)', script)
        self.assertNotIn("stopBatchOCR", script)
        self.assertNotIn("doc-upload-stop", script)
        self.assertNotIn("doc-upload-stop", (ROOT / "www/connect-document-review.html").read_text())
        self.assertIn('"Waiting for OCR" if automatic else "Failed"', worker)

    def test_queue_recovery_fences_expired_jobs(self):
        worker = (ROOT / "intelligence/ocr_jobs.py").read_text()
        self.assertIn("def _recover_expired()", worker)
        self.assertIn('policy.expired_ocr_state(', worker)
        self.assertIn('"ocr_auto_attempts": previous_attempts + 1 if automatic else 0', worker)
        self.assertIn('"ocr_status":"Processing", "ocr_started": str(time.time())', worker)

    def test_review_guard_is_shared_by_save_and_approval(self):
        upload = (ROOT / "intelligence/draft_api.py").read_text()
        approvals = (ROOT / "intelligence/approval_api.py").read_text()
        script = (ROOT / "public/connect/document-review.js").read_text()
        self.assertIn("policy.require_ocr_review_state, doc.ocr_status, ready", upload)
        self.assertIn("policy.require_ocr_review_state, doc.ocr_status, True", approvals)
        self.assertIn("ocrPending || screeningRejected", script)


    def test_initial_background_save_preserves_revision_and_ui_mapping(self):
        worker = (ROOT / "intelligence/ocr_jobs.py").read_text()
        lookup = (ROOT / "intelligence/master_lookup.py").read_text()
        script = (ROOT / "public/connect/document-review.js").read_text()
        self.assertIn("policy.initial_ocr_review(", worker)
        self.assertIn('persisted["auto_saved_revision"] = revision+1', worker)
        self.assertIn('"review_revision": revision+1', worker)
        self.assertIn("policy.is_initial_ocr_saved(", lookup)
        self.assertIn('rpc("open_document",{name})', script)
        self.assertIn("initialMappingDraft()", script)
        self.assertIn("Your local edits are unchanged", script)


    def test_invoice_needs_review_and_reference_only_candidates(self):
        script = (ROOT / "public/connect/document-review.js").read_text()
        html = (ROOT / "www/connect-document-review.html").read_text()
        draft = (ROOT / "intelligence/draft_api.py").read_text()
        approval = (ROOT / "intelligence/approval_api.py").read_text()
        self.assertIn('id="invoice-readiness"', html)
        self.assertIn("policy.require_invoice_ready, payload", draft)
        self.assertIn("policy.require_invoice_ready(payload)", approval)
        self.assertIn("reference_matches", approval)
        self.assertIn("await refreshInvoiceDuplicates()", script)
        self.assertIn("reference-only candidate(s)", script)


    def test_spreadsheet_upload_and_manual_worksheet_selection(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        worker=(ROOT/"intelligence/ocr_jobs.py").read_text()
        sandbox=(ROOT/"intelligence/ocr_sandbox.py").read_text()
        self.assertIn('.xlsx,.xls,.csv',html)
        self.assertIn('id="worksheet-select"',html)
        self.assertIn('id="worksheet-load"',html)
        self.assertIn("spreadsheet_format=spreadsheet_format",worker)
        self.assertIn('program == "python3"',sandbox)
        self.assertIn("sheetReviews.length>1",script)
        self.assertIn("No combined worksheet suggestion",script)


    def test_original_document_hover_panel_defaults_closed(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        css=(ROOT/"public/connect/desk-theme.css").read_text()
        self.assertIn('aria-expanded="false" aria-controls="doc-source-content"',html)
        self.assertIn('id="doc-source-content" class="review-source-content" hidden',html)
        self.assertIn('sourcePanel.addEventListener("pointerenter"',script)
        self.assertIn('sourcePanel.addEventListener("pointerleave"',script)
        self.assertIn('sourceMouseInside=false;setQCMode(false);setSourceOpen(false)',script)
        self.assertIn('sourceToggle.addEventListener("click"',script)
        self.assertIn('.review-source-content[hidden]{display:none!important}',css)
        self.assertIn('#review-app #doc-workspace{grid-template-columns:minmax(0,188px) minmax(0,1fr);gap:12px;align-items:start}',css)
        self.assertIn('#review-app #doc-source-panel{position:sticky;top:88px',css)


    def test_compact_master_picker_preserves_ids_and_optional_columns(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        css=(ROOT/"public/connect/desk-theme.css").read_text()
        self.assertNotIn('load.textContent="Find"',script)
        self.assertIn('select.classList.add("desk-link-native")',script)
        self.assertIn('input.setAttribute("role","combobox")',script)
        self.assertIn('timer=setTimeout(()=>search(query,serial),220)',script)
        self.assertIn('select.value=option.value',script)
        self.assertIn('id="qb-extra-columns"',html)
        self.assertIn('hiddenColumns.includes(cell.dataset.column)',script)
        self.assertIn('!rows.some(row=>rowValue(row,column).trim())',script)
        self.assertIn('td[data-column="Date"]{min-width:116px}',css)


    def test_statement_candidates_and_register_account_review(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        lookup=(ROOT/"intelligence/master_lookup.py").read_text()
        self.assertIn("result.transaction_candidates",script)
        self.assertIn("if(!allowAutomatic)return",script)
        self.assertIn("counter_account_candidate?.name",script)
        self.assertIn("Description,CounterAccountListID",html)
        self.assertIn("transaction_candidates(clean, records, cfg.provider)",lookup)


    def test_breadcrumb_only_return_to_list_and_preserves_handlers(self):
        css=(ROOT/"public/connect/desk-theme.css").read_text()
        shell=(ROOT/"public/connect/section-workspace.js").read_text()
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        self.assertIn(".connect-breadcrumb-workspace :is(#doc-back,#customer-back,#customer-cancel,#comm-create-back,#comm-channel-back,.connect-master-detail-back)",css)
        self.assertIn("#doc-detail-name{display:none!important}",css)
        self.assertIn('back:by("doc-back")',shell)
        self.assertIn('current.back.click()',shell)
        self.assertIn('base.setAttribute("aria-disabled","true")',shell)
        self.assertIn('el("doc-back").addEventListener("click",()=>perform(async()=>{\n    if(!await discard())return;',script)
        self.assertIn('id="doc-activity"',html)
        self.assertIn('id="doc-version-back"',html)
        self.assertIn('id="doc-upload-cancel"',html)


    def test_qc_mode_pins_source_and_checks_unsaved_values_without_posting(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        css=(ROOT/"public/connect/desk-theme.css").read_text()
        api=(ROOT/"finance/statement_check_api.py").read_text()
        self.assertIn('id="doc-qc-toggle"',html)
        self.assertIn('id="qc-checklist"',html)
        self.assertIn('id="doc-source-zoom"',html)
        self.assertIn('open=qcMode||open',script)
        self.assertIn('qcMode?"Exit QC":"QC Review"',script)
        self.assertIn('qcBalanceFingerprint===fingerprint',script)
        self.assertIn('check.checked=false',script)
        self.assertIn('rpc("preview_balance",{name,...draft}',script)
        self.assertIn('review-qc-mode{grid-template-columns:minmax(0,38fr) minmax(0,62fr)',css)
        self.assertIn('Manual checks are temporary, not an approval.',html)
        body=api.split("def preview_balance(",1)[1].split("def _view(",1)[0]
        self.assertIn("drafts._doc(name)",body)
        self.assertIn("policy.normalize_review",body)
        self.assertIn("rec.statement",body)
        self.assertNotIn("frappe.db.commit",body)
        self.assertNotIn(".insert(",body)


    def test_document_specific_printed_summary_does_not_change_payload(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        review=(ROOT/"intelligence/review.py").read_text()
        self.assertIn('id="printed-review-fields"',html)
        self.assertIn('OCR evidence · Review only',html)
        self.assertIn('"Credit Card Statement":{title:"Credit Card Statement"',script)
        self.assertIn('renderPrintedFields()',script)
        self.assertIn('"printed_fields": printed_review_fields(normalized, kind)',review)
        payload=script.split("function payload()",1)[1].split("function invoiceIssues",1)[0]
        self.assertNotIn("printed_fields",payload)


    def test_desktop_bank_capture_is_bounded_read_only(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        probe=(ROOT/"finance/desktop_probe.py").read_text()
        api=(ROOT/"finance/statement_check_api.py").read_text()
        self.assertIn('id="statement-desktop-start"',html)
        self.assertIn('mode:"bank_check"',script)
        self.assertIn('rpc("finish_desktop"',script)
        self.assertIn('protocol.bank_query(entity,ref,target["start"],target["end"])',probe)
        self.assertIn('checks.validate_desktop_session(state)',probe)
        self.assertIn('state["bank_index"]==len(state["bank_entities"])',probe)
        self.assertIn('if expected!=snap.scope_key:',api)
        self.assertIn('drafts._guard()',api.split("def finish_desktop(",1)[1])
        self.assertIn('rec.compare(summary,register,counters,counter_basis=',api.split("def finish_desktop(",1)[1])


    def test_desktop_bank_capture_version_fences_payment_extension(self):
        probe=(ROOT/"finance/desktop_probe.py").read_text()
        api=(ROOT/"finance/statement_check_api.py").read_text()
        self.assertIn('"bank_entities":list(protocol.BANK_ENTITIES if include_extended else protocol.BANK_MOVEMENTS)',probe)
        self.assertIn('state.get("bank_protocol")!=2',api)
        self.assertIn('state.get("bank_index")!=len(state["bank_entities"])',api)
        self.assertIn('scope["transaction_types"]=list(state["bank_entities"])',api)


    def test_frozen_qc_and_review_only_invoice_adjustments(self):
        api=(ROOT/"intelligence/approval_api.py").read_text()
        script=(ROOT/"public/connect/document-review.js").read_text()
        reviewer=(ROOT/"public/connect/accounting-approvals.js").read_text()
        self.assertIn('validation["qc_attestation"]=',api)
        self.assertIn('validation["invoice_arithmetic"]=arithmetic',api)
        self.assertIn('invoice_adjustments:adjustments',script)
        self.assertIn('preview_invoice_arithmetic',script)
        self.assertIn('data.validation.transaction_digest',reviewer)


    def test_live_account_suggestions_are_scoped_and_do_not_overwrite(self):
        api=(ROOT/"finance/statement_check_api.py").read_text()
        script=(ROOT/"public/connect/document-review.js").read_text()
        body=api.split("def desktop_account_candidates(",1)[1]
        self.assertIn("policy.require_revision",body)
        self.assertIn("!=check.review_digest",body)
        self.assertIn('row.get("status")!="Unique reference candidate"',body)
        self.assertIn('payload["rows"][index].get("QuickBooks Account")',body)
        self.assertIn('if(!select||select.value)continue;',script)
        self.assertIn('include_extended:extended',script)


    def test_desktop_match_accounts_binds_snapshot_file_automatically(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        html=(ROOT/"www/connect-document-review.html").read_text()
        probe=(ROOT/"finance/desktop_probe.py").read_text()
        api=(ROOT/"finance/statement_check_api.py").read_text()
        self.assertNotIn('id="statement-desktop-path"',html)
        self.assertIn('>Match Accounts</button>',html)
        self.assertIn('statement_check_api.validate_desktop_session(candidate)',probe)
        self.assertIn('elif not (authorize and allow_unbound):',api)


    def test_reuse_keeps_authorization_and_snapshot_guards(self):
        script=(ROOT/"public/connect/document-review.js").read_text()
        probe=(ROOT/"finance/desktop_probe.py").read_text()
        schedule=(ROOT/"finance/desktop_schedule.py").read_text()
        api=(ROOT/"finance/statement_check_api.py").read_text()
        self.assertIn('if(data.reused)',script)
        self.assertIn('desktop_registration.available()',probe)
        self.assertIn('desktop_schedule._current(row)',probe)
        self.assertIn('hmac.compare_digest(row.credential_hash or "",_digest(password))',probe)
        self.assertIn('current==target and expires>time.time()',probe)
        self.assertIn('old.get("mode")=="bank_check" and not old.get("bank_saved")',schedule)
        self.assertIn('state["bank_saved"]=True',api)


    def test_compact_review_footer_preserves_advanced_features(self):
        html=(ROOT/"www/connect-document-review.html").read_text()
        script=(ROOT/"public/connect/document-review.js").read_text()
        css=(ROOT/"public/connect/desk-theme.css").read_text()
        from html.parser import HTMLParser
        class Ids(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids=[]
            def handle_starttag(self,tag,attrs):
                values=dict(attrs)
                if "id" in values:
                    self.ids.append(values["id"])
        parser=Ids()
        parser.feed(html)
        for identity in ("statement-desktop-start","statement-online","statement-balance","statement-desktop-finish","statement-apply-accounts","statement-account","statement-history","statement-register","statement-compare","mapping-suggest","master-search","approval-validate","approval-submit"):
            self.assertEqual(parser.ids.count(identity),1)
        self.assertIn('<details id="statement-advanced"',html)
        self.assertIn('>Import register CSV</summary>',html)
        self.assertIn('el("statement-desktop-finish").hidden=!captureActive',script)
        self.assertIn('el("statement-apply-accounts").hidden=!desktopStatement||!el("statement-history").value',script)
        self.assertIn('endpoint===desktopBankBase||endpoint===statementBase',script)
        self.assertIn('id="statement-desktop-status"',html)
        self.assertIn('.review-match-panel[hidden]',css)

import base64
import json
import unittest
from abenext_connect.intelligence.draft_policy import (
    validate_original, empty_review, normalize_review, draft_key, require_revision, carry_ocr_evidence, expired_ocr_state, require_ocr_review_state,
    initial_ocr_review, is_initial_ocr_saved,
)
from abenext_connect.intelligence.document_types import CATALOG


class DraftTests(unittest.TestCase):
    def test_original(self):
        data = b"%PDF-1.7\nsample"
        name, media, raw, digest = validate_original("Bank.pdf", base64.b64encode(data).decode())
        self.assertEqual(raw, data)
        self.assertEqual(media, "application/pdf")
        self.assertEqual(len(digest), 64)
        for name in ("../Bank.pdf", "Bank.png", "Bank.exe"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_original(name, base64.b64encode(data).decode())
        with self.assertRaises(ValueError):
            validate_original("Bank.pdf", "!!!")

    def test_scope_and_revision(self):
        self.assertNotEqual(draft_key("a","1","x"), draft_key("b","1","x"))
        self.assertNotEqual(draft_key("a","1","x"), draft_key("a","2","x"))
        require_revision(1, 1)
        for bad in (0, True, "1"):
            with self.assertRaises(ValueError):
                require_revision(1, bad)

    def test_review_schema(self):
        payload = empty_review("Bank Statement")
        fields, columns, _ = CATALOG["Bank Statement"]
        row = {key:"" for key in columns}
        row["Description"] = "Office rent"
        row["Withdrawal"] = "250.00"
        result = normalize_review("Bank Statement", payload["fields"], [row])
        self.assertEqual(result["rows"][0]["Withdrawal"], "250.00")
        with self.assertRaises(ValueError):
            normalize_review("Bank Statement", {"Untrusted":"x"}, [])
        with self.assertRaises(ValueError):
            normalize_review("Bank Statement", payload["fields"], [{"Bad":"x"}])
        with self.assertRaises(ValueError):
            normalize_review("Bank Statement", payload["fields"], [row]*201)

    def test_invoice_separate_account_and_legacy_shape(self):
        kind = "Vendor Bill"
        fields = empty_review(kind)["fields"]
        old = {"Description": "Training", "Quantity": "4", "Rate": "170",
               "Amount": "680", "QuickBooks Item/Account": "ITEM-1"}
        # Historical approvals must retain the original serialized row shape.
        self.assertEqual(normalize_review(kind, fields, [old])["rows"], [old])
        new = dict(old, **{"QuickBooks Account": "ACCOUNT-1"})
        self.assertEqual(normalize_review(kind, fields, [new])["rows"], [new])
        with self.assertRaises(ValueError):
            normalize_review(kind, fields, [dict(new, Unknown="bad")])

    def test_completed_ocr_survives_save_and_approval(self):
        raw = json.dumps({"revision": 0, "source_digest": "a"*64, "screening": "No threat reported by local scanner", "review": {"suggested_type": "Sales Invoice"}, "page_count": 2})
        saved = carry_ocr_evidence("Suggestions ready", raw, "a"*64, 0, 1)
        self.assertEqual(saved["ocr_status"], "Suggestions ready")
        self.assertEqual(saved["ocr_token"], "")
        result = json.loads(saved["ocr_result"])
        self.assertEqual(result["revision"], 1)
        self.assertEqual(result["extraction_revision"], 0)
        self.assertEqual(result["page_count"], 2)
        approved = carry_ocr_evidence(saved["ocr_status"], saved["ocr_result"], "a"*64, 1, 1)
        self.assertEqual(json.loads(approved["ocr_result"]), result)

    def test_stale_or_unverified_ocr_is_not_carried(self):
        evidence = {"revision": 2, "source_digest": "a"*64, "screening": "No threat reported by local scanner", "review": {}}
        for state, raw, digest, revision in (
                ("Processing", json.dumps(evidence), "a"*64, 2),
                ("Suggestions ready", json.dumps(evidence), "b"*64, 2),
                ("Suggestions ready", json.dumps(evidence), "a"*64, 1),
                ("Suggestions ready", json.dumps(dict(evidence, screening="Unknown")), "a"*64, 2),
                ("Suggestions ready", "invalid", "a"*64, 2)):
            with self.subTest(state=state, raw=raw, digest=digest, revision=revision):
                self.assertEqual(carry_ocr_evidence(state, raw, digest, revision, revision+1)["ocr_result"], "")
        self.assertEqual(carry_ocr_evidence("Screening rejected", "", "a"*64, 2, 3)["ocr_status"], "Screening rejected")

    def test_expired_automatic_ocr_retries_once(self):
        for state in ("Queued", "Processing"):
            self.assertEqual(expired_ocr_state(state, 1, 0, "Draft", False, True), "Waiting for OCR")
            for attempts, revision, status, recycled in ((0, 0, "Draft", False), (2, 0, "Draft", False),
                    (1, 1, "Draft", False), (1, 0, "Approved for review", False), (1, 0, "Draft", True)):
                self.assertEqual(expired_ocr_state(state, attempts, revision, status, recycled, True), "Expired; retry")
            self.assertEqual(expired_ocr_state(state, 1, 0, "Draft", False, False), "Draft changed; rerun OCR")
        self.assertEqual(expired_ocr_state("Screening rejected", 1, 0, "Draft", False, True), "Screening rejected")

    def test_active_ocr_cannot_be_saved_or_submitted(self):
        for state in ("Waiting for OCR", "Queued", "Processing"):
            for ready in (False, True):
                with self.assertRaises(ValueError):
                    require_ocr_review_state(state, ready)
        require_ocr_review_state("Suggestions ready", True)
        require_ocr_review_state("Not run", True)
        require_ocr_review_state("Screening rejected", False)
        with self.assertRaises(ValueError):
            require_ocr_review_state("Screening rejected", True)


    def test_initial_ocr_review_saves_only_structured_suggestions(self):
        row = dict.fromkeys(CATALOG["Bank Statement"][1], "")
        row.update({"Description": "Receipt", "Date": "2026-03-01", "Deposit": "10.00"})
        evidence = {"revision": 0, "source_digest": "a"*64, "preview_only": False,
                    "screening": "No threat reported by local scanner", "all_pages_readable": True,
                    "page_count": 2, "processed_pages": 2,
                    "review": {"suggested_type": "Bank Statement", "field_candidates": {"Institution": "Example Bank"},
                               "row_candidates": {"rows": [row], "skipped": 0}}}
        blank = json.dumps(empty_review())
        result = initial_ocr_review(blank, "Draft", 0, False, "a"*64, evidence)
        self.assertEqual(result["kind"], "Bank Statement")
        self.assertEqual(result["fields"]["Currency"], "")
        self.assertEqual(result["rows"], [row])
        for args in ((blank, "Pending Approval", 0, False, "a"*64, evidence),
                     (blank, "Draft", 1, False, "a"*64, evidence),
                     (blank, "Draft", 0, True, "a"*64, evidence),
                     (blank, "Draft", 0, False, "b"*64, evidence),
                     (json.dumps(result), "Draft", 0, False, "a"*64, evidence),
                     (blank, "Draft", 0, False, "a"*64, dict(evidence, preview_only=True)),
                     (blank, "Draft", 0, False, "a"*64, dict(evidence, all_pages_readable=False)),
                     (blank, "Draft", 0, False, "a"*64, dict(evidence, processed_pages=1))):
            self.assertIsNone(initial_ocr_review(*args))
        row["QuickBooks Account"] = "unverified"
        self.assertIsNone(initial_ocr_review(blank, "Draft", 0, False, "a"*64, evidence))

    def test_initial_ocr_saved_revision_is_not_a_manual_review(self):
        evidence = {"revision": 1, "extraction_revision": 0, "auto_saved_revision": 1,
                    "source_digest": "a"*64, "preview_only": False,
                    "screening": "No threat reported by local scanner"}
        encoded = json.dumps(evidence)
        self.assertTrue(is_initial_ocr_saved("Draft", 1, "a"*64, encoded))
        self.assertFalse(is_initial_ocr_saved("Draft", 2, "a"*64, encoded))
        self.assertFalse(is_initial_ocr_saved("Ready for review", 1, "a"*64, encoded))
        self.assertFalse(is_initial_ocr_saved("Draft", 1, "b"*64, encoded))
        self.assertFalse(is_initial_ocr_saved("Draft", 1, "a"*64, "{}"))


    def test_invoice_readiness_requires_explicit_review(self):
        from abenext_connect.intelligence.draft_policy import invoice_ready_issues, require_invoice_ready
        draft = empty_review("Invoice (direction unverified)")
        self.assertIn("Confirm Sales Invoice or Vendor Bill", invoice_ready_issues(draft))
        self.assertIn("Confirm Tax", invoice_ready_issues(draft))
        with self.assertRaises(ValueError):
            require_invoice_ready(draft)
        draft = empty_review("Sales Invoice")
        draft["fields"].update({"Party":"C1","Reference":"0001","Date":"2026-10-05","Currency":"USD","Total":"10.00","Tax":"0.00"})
        draft["rows"] = [dict.fromkeys(CATALOG["Sales Invoice"][1], "")]
        draft["rows"][0]["Description"] = "Service"
        require_invoice_ready(draft)
        draft["fields"]["Tax"] = ""
        with self.assertRaises(ValueError):
            require_invoice_ready(draft)
        require_invoice_ready(empty_review("Bank Statement"))


    def test_spreadsheet_upload_formats(self):
        for filename,raw,mime in (
            ("Statement.xlsx",b"PK\x03\x04sample","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
            ("Statement.xls",b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1sample","application/vnd.ms-excel"),
            ("Statement.csv",b"Date,Description,Amount\n2026-03-01,Fee,10","text/csv")):
            self.assertEqual(validate_original(filename,base64.b64encode(raw).decode())[1],mime)
        for filename,raw in (("Fake.xlsx",b"%PDF-1.7"),("Fake.xls",b"PK\x03\x04"),("Fake.csv",b"\x00bad"),("Macro.xlsm",b"PK\x03\x04")):
            with self.assertRaises(ValueError):
                validate_original(filename,base64.b64encode(raw).decode())

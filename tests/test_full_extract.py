import unittest
from pathlib import Path
from abenext_connect.intelligence.full_extract import extract_full,pages_from_info
from abenext_connect.intelligence.classifier import MAX_TEXT_CHARS, MAX_FULL_TEXT_CHARS
from abenext_connect.intelligence.review import review_text
from abenext_connect.intelligence.ocr_sandbox import ScreeningRejected


class FullOCRTests(unittest.TestCase):
    def test_info(self):
        self.assertEqual(pages_from_info("Pages: 12\nEncrypted: no\n"),12)
        for value in ("Pages: 13\nEncrypted: no\n","Pages: 2\nEncrypted: yes\n","Encrypted: no\n"):
            with self.assertRaises(ValueError):pages_from_info(value)

    def test_all_pages_and_screening_first(self):
        calls=[]
        def runner(program,args,directory):
            calls.append(program)
            if program=="pdfinfo":
                (Path(directory)/"pdfinfo.txt").write_text("Pages: 4\nEncrypted: no\n")
            if program=="pdftotext":
                Path(args[-1]).write_text("Invoice number: INV-001\nDate: 2026-11-01\nTotal amount: 100.00\n")
        result=extract_full(b"%PDF-1.7",language="eng",runner=runner)
        self.assertEqual(calls[0],"clamscan")
        self.assertEqual(result["processed_pages"],4)
        self.assertFalse(result["preview_only"])
        self.assertTrue(result["all_pages_readable"])

    def test_scanner_rejects_before_parser(self):
        def runner(program,args,directory):
            self.assertEqual(program,"clamscan")
            raise ScreeningRejected("Rejected")
        with self.assertRaises(ScreeningRejected):
            extract_full(b"%PDF-1.7",language="eng",runner=runner)

    def test_no_silent_truncation(self):
        def runner(program,args,directory):
            if program=="pdfinfo":
                (Path(directory)/"pdfinfo.txt").write_text("Pages: 12\nEncrypted: no\n")
            if program=="pdftotext":Path(args[-1]).write_text("x"*(MAX_FULL_TEXT_CHARS//12+1))
        with self.assertRaises(ValueError):
            extract_full(b"%PDF-1.7",language="eng",runner=runner)

    def test_long_statement_preserves_late_transaction_rows(self):
        # Replicate a long layout-preserving statement without private data.
        def runner(program,args,directory):
            if program == "pdfinfo":
                (Path(directory)/"pdfinfo.txt").write_text("Pages: 12\nEncrypted: no\n")
            if program == "pdftotext":
                page = int(args[args.index("-f")+1])
                content = ("Bank account statement\n" if page == 1 else "") + ("Information line " + " "*240 + "\n")*12
                if page == 12:
                    content += "\nDate | Description | Withdrawal | Deposit | Balance\n2026-03-31 | Final transfer | 25.00 | | 75.00\n"
                Path(args[-1]).write_text(content)
        result = extract_full(b"%PDF-1.7", language="eng", runner=runner)
        self.assertEqual(result["processed_pages"], 12)
        self.assertGreater(sum(p["characters"] for p in result["pages"]), MAX_TEXT_CHARS)
        self.assertEqual(result["review"]["suggested_type"], "Bank Statement")
        self.assertTrue(any(row["Description"] == "Final transfer" for row in result["review"]["row_candidates"]["rows"]))

    def test_manual_review_keeps_original_limit(self):
        with self.assertRaises(ValueError):
            review_text("x"*(MAX_TEXT_CHARS+1))
        with self.assertRaises(ValueError):
            review_text("x"*(MAX_FULL_TEXT_CHARS+1), full_document=True)


    def test_spreadsheet_cells_preserve_empty_debit_credit(self):
        import json
        calls=[]
        def runner(program,args,directory):
            calls.append(program)
            if program=="python3":
                self.assertEqual(args[0],"-I")
                Path(args[-1]).write_text(json.dumps([{"name":"Statement","warnings":[],"rows":[
                    ["Bank Statement"],["Institution","Example Bank"],["Currency","USD"],
                    ["Opening Balance","100.00"],["Closing Balance","105.00"],
                    ["Date","Description","Withdrawal","Deposit","Balance"],
                    ["2026-03-01","Receipt","","10.00","110.00"],
                    ["2026-03-02","Fee","5.00","","105.00"]
                ]}]))
        result=extract_full(b"PK\x03\x04sample",language="eng",runner=runner,spreadsheet_format=".xlsx")
        self.assertEqual(calls,["clamscan","python3"])
        self.assertTrue(result["all_pages_readable"])
        self.assertEqual(result["review"]["suggested_type"],"Bank Statement")
        self.assertEqual(result["review"]["field_candidates"]["Opening Balance"],"100.00")
        rows=result["review"]["row_candidates"]["rows"]
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]["Deposit"],"10.00")
        self.assertEqual(rows[1]["Withdrawal"],"5.00")

    def test_multi_sheet_never_combines_accounting_data(self):
        import json
        def runner(program,args,directory):
            if program=="python3":
                sheets=[{"name":name,"warnings":[],"rows":[["Invoice"],["Invoice No",ref],["Total","10.00"],["Bill To","Example Customer"]]} for name,ref in (("First","001"),("Second","002"))]
                Path(args[-1]).write_text(json.dumps(sheets))
        result=extract_full(b"PK\x03\x04sample",language="eng",runner=runner,spreadsheet_format=".xlsx")
        self.assertFalse(result["all_pages_readable"])
        self.assertEqual(len(result["sheet_reviews"]),2)
        self.assertEqual(result["review"]["suggested_type"],"Other Documents")
        self.assertEqual(result["sheet_reviews"][0]["review"]["field_candidates"]["Reference"],"001")

    def test_csv_reader_real_cells(self):
        import subprocess
        import sys
        def runner(program,args,directory):
            if program=="python3":
                # Exercise the fixed reader on a synthetic CSV, not on a private
                # upload. Production uses the resource-limited sandbox.
                subprocess.run([sys.executable,*args],check=True,timeout=10)
        raw=b"Bank Statement\nInstitution,Example Bank\nCurrency,USD\nOpening Balance,100.00\nClosing Balance,105.00\nDate,Description,Withdrawal,Deposit,Balance\n2026-03-01,Receipt,,10.00,110.00\n2026-03-02,Fee,5.00,,105.00\n"
        result=extract_full(raw,language="eng",runner=runner,spreadsheet_format=".csv")
        self.assertEqual(result["review"]["suggested_type"],"Bank Statement")
        self.assertEqual(len(result["review"]["row_candidates"]["rows"]),2)

    def test_spreadsheet_scanner_rejection_prevents_reader(self):
        def runner(program,args,directory):
            self.assertEqual(program,"clamscan")
            raise ScreeningRejected("Rejected")
        with self.assertRaises(ScreeningRejected):
            extract_full(b"PK\x03\x04sample",language="eng",runner=runner,spreadsheet_format=".xlsx")

    def test_incomplete_formula_cache_cannot_autosave(self):
        import json
        def runner(program,args,directory):
            if program=="python3":
                Path(args[-1]).write_text(json.dumps([{"name":"Invoice","warnings":["Missing cached result"],"incomplete":True,"rows":[["Invoice"],["Invoice No","123"],["Bill To","Customer"],["Total","10.00"]]}]))
        result=extract_full(b"PK\x03\x04sample",language="eng",runner=runner,spreadsheet_format=".xlsx")
        self.assertFalse(result["all_pages_readable"])
        self.assertIn("Spreadsheet review",result["review"]["field_review_notes"])


    def test_header_only_bank_export_is_not_a_generic_ledger(self):
        from abenext_connect.intelligence.full_extract import _worksheet_review
        text="Date | Description | Withdrawal | Deposit | Balance\n2026-03-01 | Deposit from customer | | 20.00 | 120.00"
        result=_worksheet_review(text,"CSV")
        self.assertEqual(result["suggested_type"],"Bank Statement")
        self.assertFalse(result["type_selected_by_operator"])
        self.assertEqual(len(result["row_candidates"]["rows"]),1)
        ledger=text.replace("Withdrawal","Debit").replace("Deposit |","Credit |")
        self.assertEqual(_worksheet_review(ledger,"Ledger")["suggested_type"],"Other Documents")

    def test_scanned_pdf_uses_layout_preserving_image_ocr(self):
        calls=[]
        def runner(program,args,directory):
            calls.append(program)
            if program=="pdfinfo":
                (Path(directory)/"pdfinfo.txt").write_text("Pages: 1\nEncrypted: no\n")
            elif program=="pdftotext":
                Path(args[-1]).write_text("")
            elif program=="pdftoppm":
                Path(args[-1]+".png").write_bytes(b"sample")
            elif program=="tesseract":
                self.assertIn("preserve_interword_spaces=1",args)
                Path(args[1]+".txt").write_text("Invoice\nInvoice No: 001\nBill To: Example Customer\nTotal: 10.00")
        result=extract_full(b"%PDF-1.7",language="eng",runner=runner)
        self.assertEqual(calls,["clamscan","pdfinfo","pdftotext","pdftoppm","tesseract"])
        self.assertEqual(result["pages"][0]["method"],"OCR")
        self.assertEqual(result["review"]["field_candidates"]["Reference"],"001")

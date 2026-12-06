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

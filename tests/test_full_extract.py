import unittest
from pathlib import Path
from abenext_connect.intelligence.full_extract import extract_full,pages_from_info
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
                (Path(directory)/"pdfinfo.txt").write_text("Pages: 2\nEncrypted: no\n")
            if program=="pdftotext":Path(args[-1]).write_text("x"*15000)
        with self.assertRaises(ValueError):
            extract_full(b"%PDF-1.7",language="eng",runner=runner)

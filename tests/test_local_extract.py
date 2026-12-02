import unittest
from pathlib import Path
from unittest.mock import patch
from abenext_connect.intelligence.local_extract import extract_preview


class LocalExtractTests(unittest.TestCase):
    def test_bad_input(self):
        with self.assertRaises(ValueError):
            extract_preview(b"not a document")
        with self.assertRaises(ValueError):
            extract_preview(b"%PDF-1.7", language="--bad")

    def test_text_pdf(self):
        def fake_run(program, args, directory):
            self.assertEqual(program, "pdftotext")
            Path(args[-1]).write_text("Vendor Bill: sample readable document content for review.\f")
        with patch("abenext_connect.intelligence.local_extract._run", side_effect=fake_run):
            result = extract_preview(b"%PDF-1.7")
        self.assertEqual(result["mode"], "PDF text")
        self.assertTrue(result["preview_only"])

    def test_image_ocr(self):
        def fake_run(program, args, directory):
            self.assertEqual(program, "tesseract")
            Path(args[1]+".txt").write_text("Sample invoice text. Total amount due, reference to be reviewed.")
        with patch("abenext_connect.intelligence.local_extract._run", side_effect=fake_run):
            result = extract_preview(b"\xff\xd8\xffsample")
        self.assertEqual(result["mode"], "Local OCR")
        self.assertTrue(result["review"]["review_required"])

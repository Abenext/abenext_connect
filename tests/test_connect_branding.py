import unittest
from pathlib import Path
import hashlib

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class BrandingTests(unittest.TestCase):
    def test_original_logo(self):
        raw=(ROOT/"public/connect/abenext-logo.png").read_bytes()
        self.assertTrue(raw.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertEqual(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest(),
                         "324c50699f645a2b641165f3a8228af08a779ef3")
    def test_shared_brand_on_connect_routes(self):
        pages=list((ROOT/"www").glob("connect*.html"))
        self.assertGreaterEqual(len(pages),11)
        for page in pages:
            self.assertIn("templates/includes/connect_brand.html",page.read_text(),page.name)

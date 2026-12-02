import unittest
from abenext_connect.finance.desktop_probe_protocol import site_origin


class OriginTests(unittest.TestCase):
    def test_configured(self):
        self.assertEqual(site_origin("https://books.example.com/", "unused"), "https://books.example.com")

    def test_site_fallback(self):
        self.assertEqual(site_origin(None, "Books.Example.COM"), "https://books.example.com")

    def test_no_untrusted_origin(self):
        for invalid in ("http://example.com", "https://user:pass@example.com",
                        "https://example.com/path", "https://example.com?x=1",
                        "https://example.com#x"):
            with self.subTest(origin=invalid), self.assertRaises(ValueError):
                site_origin(invalid, "example.com")
        for invalid in ("site1", "../example.com", "example.com/path"):
            with self.subTest(site=invalid), self.assertRaises(ValueError):
                site_origin(None, invalid)

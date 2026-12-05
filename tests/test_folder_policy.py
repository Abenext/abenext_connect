import unittest

from abenext_connect.intelligence.folder_policy import clean_name, folder_id


class FolderPolicyTests(unittest.TestCase):
    def test_folder_names(self):
        self.assertEqual(clean_name("  Purchase Invoices  "), "Purchase Invoices")
        self.assertEqual(clean_name("Cafe\u0301"), "Café")
        for value in ("", " ", ".", "..", "../outside", "a/b", "a\\b",
                      "a\x00b", "a\nb", "a:b", "a" * 81, None, 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                clean_name(value)

    def test_identity_is_company_and_parent_scoped(self):
        base = folder_id("company-a", "", "Invoices")
        self.assertEqual(len(base), 64)
        self.assertEqual(base, folder_id("company-a", "", "INVOICES"))
        self.assertNotEqual(base, folder_id("company-b", "", "Invoices"))
        self.assertNotEqual(base, folder_id("company-a", "parent", "Invoices"))

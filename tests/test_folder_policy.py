import unittest

from abenext_connect.intelligence.folder_policy import clean_name, folder_id, clean_file_name, archive_entry_name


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

    def test_display_filename_keeps_original_extension(self):
        self.assertEqual(clean_file_name("  December Invoice.PDF  ", "source.pdf"),
                         "December Invoice.PDF")
        for value in ("../source.pdf", "source.exe", "CON.pdf", "x"*141+".pdf"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                clean_file_name(value, "source.pdf")

    def test_archive_entries_are_flat_and_unique(self):
        self.assertEqual(archive_entry_name(1, "Invoice.pdf"), "01 - Invoice.pdf")
        self.assertNotEqual(archive_entry_name(1, "Invoice.pdf").casefold(),
                            archive_entry_name(2, "invoice.pdf").casefold())
        with self.assertRaises(ValueError):
            archive_entry_name(1, "../invoice.pdf")


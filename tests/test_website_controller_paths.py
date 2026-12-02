"""Frappe v15 TemplatePage normalizes hyphens to underscores for controllers."""
from pathlib import Path
import unittest

WWW = Path(__file__).resolve().parents[1] / "abenext_connect" / "www"


class WebsiteControllerPaths(unittest.TestCase):
    def test_all_connect_pages_have_resolvable_controller(self):
        pages = sorted(WWW.glob("connect*.html"))
        self.assertGreaterEqual(len(pages), 12)
        for page in pages:
            controller = page.with_name(page.stem.replace("-", "_") + ".py")
            self.assertTrue(controller.is_file(), page.name)
            self.assertIn("def get_context(", controller.read_text(), controller.name)
        self.assertEqual(list(WWW.glob("connect-*.py")), [])

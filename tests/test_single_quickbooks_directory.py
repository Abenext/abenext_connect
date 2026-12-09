"""Navigation regression contracts; live browser testing remains required."""
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"


class SingleQuickBooksDirectory(unittest.TestCase):
    def test_one_configuration_directory(self):
        directory=(ROOT/"public/connect/record-directory.js").read_text()
        self.assertIn('directory("saved",{title:"QuickBooks configurations"',directory)
        self.assertNotIn('directory("desktop-company"',directory)
        self.assertNotIn('directory("online-company"',directory)

    def test_exact_provider_route_and_config(self):
        source=(ROOT/"public/connect/quickbooks.js").read_text()
        self.assertIn('new URLSearchParams({configuration:doc.name})',source)
        for name,provider in (("desktop","Desktop"),("online","Online")):
            script=(ROOT/f"public/connect/{name}.js").read_text()
            self.assertIn('row.name!==selected||row.provider!=="'+provider+'"',script)
            self.assertIn('rpc("status",{configuration:selected})',script)
            self.assertIn('window.location.replace("/connect-quickbooks")',script)
            template=(ROOT/f"www/connect-{name}.html").read_text()
            self.assertIn(f'id="{name}-workspace" hidden',template)
            self.assertNotIn("record-directory.js",template)

    def test_oauth_return_preserves_selection(self):
        source=(ROOT/"finance/online_api.py").read_text()
        self.assertIn('frappe.local.response["location"]="/connect-online?configuration="+cfg.name',source)

import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class ConnectUIAlignmentTests(unittest.TestCase):
    def test_sidebar(self):
        nav=(ROOT/"templates/includes/connect_nav.html").read_text()
        self.assertIn("connect-sidebar-brand",nav)
        self.assertIn("aria-current",nav)
        self.assertIn("/connect-login?next=/connect",nav)
        self.assertIn("connect-nav-icon",nav)
    def test_typography_and_mobile(self):
        css=(ROOT/"public/connect/connect.css").read_text()
        for token in ("--sidebar:248px","Inter,system-ui","Manrope,system-ui","@media(max-width:760px)","min-height:44px","accent-color:var(--cta)"):
            self.assertIn(token,css)
    def test_dashboard_has_real_routes(self):
        page=(ROOT/"www/connect.html").read_text()
        for route in ("/connect-customers","/connect-quickbooks","/connect-master-sync","/connect-sharefile"):
            self.assertIn(route,page)

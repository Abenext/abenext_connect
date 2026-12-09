"""Source-level navigation regression checks; browser verification is separate."""
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class MasterSyncNavigation(unittest.TestCase):
    def test_list_first_and_detail_hidden(self):
        page=(ROOT/"www/connect-master-sync.html").read_text()
        self.assertIn('id="sync-record-detail" hidden',page)
        self.assertIn('id="sync-link-fields" hidden',page)
        shared=(ROOT/"public/connect/record-directory.js").read_text()
        self.assertIn('directory("sync-company",{title:"Master Synchronization"',shared)
        self.assertIn('byId("sync-company-tools"),byId("sync-record-panel")',shared)

    def test_direct_link_requires_current_capture(self):
        js=(ROOT/"public/connect/master-sync.js").read_text()
        self.assertIn('connectShowDetail?.(cfg)',js)
        self.assertIn('latest.snapshot!==context.get("snapshot")',js)
        self.assertIn('!latest.action_ready',js)
        self.assertIn('el("sync-record-detail").hidden=!row',js)

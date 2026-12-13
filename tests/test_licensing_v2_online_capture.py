"""Source-level fencing regressions; live Intuit/Frappe verification is separate."""
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"

class OnlineCaptureV2(unittest.TestCase):
    def test_stable_page_grant_and_no_direct_provider_call(self):
        source=(ROOT/"finance/online_api.py").read_text()
        body=source.split("def capture_page(",1)[1].split("def snapshots(",1)[0]
        self.assertIn('guard.require_write("connect.finance")',body)
        self.assertIn('key("online-capture-page-v2",cfg.name,capture,kind,start)',body)
        self.assertIn('rows=usage.execute(',body)
        self.assertIn('feature="connect.finance",action="sync"',body)
        self.assertIn('payload=payload,invoke=read_page',body)
        self.assertIn("except licensing_client.ClientError:",body)
        self.assertIn("No automatic retry",body)
        self.assertLess(body.index("rows=usage.execute("),body.index("q.append_page(state,rows)"))

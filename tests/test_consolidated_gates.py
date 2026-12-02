import unittest
from abenext_connect.entitlements import scoped_available, FEATURE_IDS
from abenext_connect.intelligence.full_extract import scan_original
from abenext_connect.intelligence.ocr_sandbox import ScreeningRejected

class ConsolidatedGateTests(unittest.TestCase):
    def test_all_scoped_features_deny(self):
        for feature in FEATURE_IDS:
            self.assertFalse(scoped_available(feature,"a"*64,"b"*64))
        self.assertFalse(scoped_available("unknown","a"*64,"b"*64))
    def test_scan_exact_bytes(self):
        from pathlib import Path
        raw=b"%PDF-1.7"
        def runner(program,args,directory):
            self.assertEqual(program,"clamscan")
            self.assertEqual(Path(args[-1]).read_bytes(),raw)
        scan_original(raw,runner=runner)
    def test_scanner_fails_closed(self):
        def runner(*args):raise ScreeningRejected("Rejected")
        with self.assertRaises(ScreeningRejected):scan_original(b"%PDF-1.7",runner=runner)

import hashlib
import tempfile
import unittest
from pathlib import Path

from abenext_connect.catalog import feature_catalog
from abenext_connect.entitlements import FEATURE_IDS, UnconfiguredEntitlements
from tools.check_qb_baseline import classify, report


class FoundationTests(unittest.TestCase):
    def test_catalog_is_frozen_and_disabled(self):
        rows = feature_catalog()
        self.assertEqual(len(rows), 11)
        self.assertEqual({row["feature_id"] for row in rows}, FEATURE_IDS)
        self.assertFalse(any(row["enabled"] for row in rows))

    def test_entitlement_default_denies_all(self):
        adapter = UnconfiguredEntitlements()
        for feature in FEATURE_IDS | {"unknown"}:
            self.assertFalse(adapter.allows(feature))

    def test_baseline_states(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            before = hashlib.sha256(b"old").hexdigest()
            after = hashlib.sha256(b"new").hexdigest()
            entry = {"path": "example.py", "before": before, "after": after}
            manifest = {"master_commit": "test", "files": [entry]}
            file = root / "example.py"
            self.assertEqual(classify(root, entry)[0], "missing")
            file.write_bytes(b"old")
            self.assertEqual(report(root, manifest)["overall"], "before")
            file.write_bytes(b"new")
            self.assertEqual(report(root, manifest)["overall"], "after")
            file.write_bytes(b"other")
            self.assertEqual(report(root, manifest)["overall"], "mixed_or_unknown")
            file.unlink()
            file.symlink_to(root / "elsewhere")
            self.assertEqual(classify(root, entry)[0], "unsafe")

    def test_new_patch_file_absent_is_before(self):
        with tempfile.TemporaryDirectory() as tmp:
            entry = {"path": "new.py", "before": None, "after": "test"}
            self.assertEqual(classify(Path(tmp), entry), ("before", None))


if __name__ == "__main__":
    unittest.main()

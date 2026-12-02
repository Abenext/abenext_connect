import unittest
from pathlib import Path
from abenext_connect.catalog import feature_catalog

class CatalogWorkspaceTests(unittest.TestCase):
    def test_routes_are_real_and_entitlements_still_disabled(self):
        www=Path(__file__).resolve().parents[1]/"abenext_connect"/"www"
        rows=feature_catalog()
        self.assertEqual(len(rows),11)
        for row in rows:
            self.assertFalse(row["enabled"])
            self.assertTrue(row["description"])
            if row["route"]:
                self.assertTrue((www/(row["route"].lstrip("/")+".html")).is_file())
            else:
                self.assertEqual(row["status"],"Development pending")
        self.assertEqual({r["code"] for r in rows if not r["route"]},{"C05","C06","C07","C08"})

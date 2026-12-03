import json
import tempfile
import unittest
from pathlib import Path
from tools.check_schema_collisions import check, manifest_from_source

class SchemaCollisionTests(unittest.TestCase):
    def test_case_insensitive_conflict(self):
        inventory = {"doctypes": [{"name": "Example"}], "modules": [], "roles": []}
        manifest = {"doctypes": ["example"], "modules": [], "roles": []}
        self.assertEqual(check(inventory, manifest)["status"], "blocked")

    def test_duplicate_manifest(self):
        with self.assertRaises(ValueError):
            check({"doctypes": [], "modules": [], "roles": []},
                  {"doctypes": [], "modules": ["A", "a"], "roles": []})

    def test_source_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / "abenext_connect"
            schema = app / "abenext_connect" / "doctype" / "example"
            schema.mkdir(parents=True)
            (app / "modules.txt").write_text("Abenext Connect\n")
            (schema / "example.json").write_text(json.dumps({"name": "Example"}))
            fixtures = app / "fixtures"
            fixtures.mkdir()
            (fixtures / "role.json").write_text(json.dumps([{"doctype": "Role", "name": "Example Role"}]))
            self.assertEqual(manifest_from_source(directory),
                {"doctypes": ["Example"], "modules": ["Abenext Connect"], "roles": ["Example Role"]})

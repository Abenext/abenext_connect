import ast
from pathlib import Path
import unittest


class EmailScheduleContractTests(unittest.TestCase):
    def test_internal_import_uses_resolved_company(self):
        path=Path(__file__).resolve().parents[1]/"abenext_connect/communications/email_api.py"
        module=ast.parse(path.read_text())
        fn=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=="_import_current")
        self.assertFalse(any(isinstance(n,ast.Name) and n.id=="company_scope" for n in ast.walk(fn)))
        self.assertTrue(any(isinstance(n,ast.Attribute) and isinstance(n.value,ast.Name) and n.value.id=="company" and n.attr=="name" for n in ast.walk(fn)))

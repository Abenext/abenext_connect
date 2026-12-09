"""Regression coverage for stored preferences and scope boundaries."""
import ast
import unittest
from pathlib import Path
from abenext_connect.finance import master_preview as preview

ROOT=Path(__file__).resolve().parents[1]/"abenext_connect"


class DesktopPreferences(unittest.TestCase):
    def test_normalize_without_credentials_or_consent(self):
        module=ast.parse((ROOT/"finance/desktop_preferences.py").read_text())
        fn=next(n for n in module.body if isinstance(n,ast.FunctionDef) and n.name=="normalize")
        ns={"MODES":("preview","snapshot","transaction_check"),"preview":preview}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),"<preferences>","exec"),ns)
        self.assertEqual(ns["normalize"]("C:/QB/Company.qbw","snapshot"),("c:\\qb\\company.qbw","snapshot"))
        for path,mode in [("relative.qbw","preview"),("C:/QB/Company.qbw","post")]:
            with self.assertRaises(ValueError):ns["normalize"](path,mode)

    def test_configuration_revision_and_no_activation(self):
        api=(ROOT/"finance/desktop_preferences.py").read_text()
        self.assertIn('cfg.check_permission("write")',api)
        self.assertIn("row.configuration_revision == revision",api)
        self.assertIn("str(cfg.modified) != expected_modified",api)
        self.assertNotIn("credential_hash",api)
        self.assertNotIn("scoped_available",api)
        js=(ROOT/"public/connect/quickbooks.js").read_text()
        self.assertIn("await loadPreferences()",js)
        self.assertIn('el("probe-consent").checked = false',js)
        self.assertIn("await savePreferences()",js)

"""Offline evidence-state checks; no provider or database access."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


def load_progress():
    frappe = types.ModuleType("frappe")
    frappe.whitelist = lambda **kw: lambda fn: fn
    api = types.ModuleType("abenext_connect.api")
    api.foundation_access = lambda user: user == "Administrator"
    spec = importlib.util.spec_from_file_location(
        "abenext_connect._setup_progress_test",
        Path(__file__).resolve().parents[1] / "abenext_connect/setup_progress.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"frappe": frappe, "abenext_connect.api": api}):
        spec.loader.exec_module(module)
    return module


class SetupProgressTests(unittest.TestCase):
    def setUp(self):
        self.p = load_progress()
        self.cfg = types.SimpleNamespace(provider="Desktop")

    def test_empty_setup(self):
        rows = self.p._steps(None, None, None, False, "", 0, False, 0, 0, False)
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(r["state"] == "pending" for r in rows))

    def test_saved_read_is_not_production_authorization(self):
        rows = self.p._steps("customer", self.cfg, "scope", True, "Snapshot saved",
                             42, True, 2, 1, False)
        self.assertEqual([r["state"] for r in rows], ["done"] * 4 + ["pending"] * 6)

    def test_running_and_failed(self):
        for status, expected in (("Reading", "running"), ("Read failed or closed", "error")):
            rows = self.p._steps("customer", self.cfg, None, False, status, 0, False, 0, 0, False)
            self.assertEqual(rows[1]["state"], "pending")
            self.assertEqual(rows[3]["state"], expected)
            self.assertEqual(rows[-1]["state"], "pending")

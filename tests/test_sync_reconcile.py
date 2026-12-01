import hashlib
import unittest

from abenext_connect.sync.reconcile import (
    Action, Baseline, Direction, Scope, Snapshot, operation_key, plan,
)


def snapshot(identity, text, version="1"):
    return Snapshot(identity, version, hashlib.sha256(text.encode()).hexdigest())


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.local = snapshot("portal-1", "old")
        self.remote = snapshot("provider-1", "old")
        self.base = Baseline(self.local, self.remote)

    def test_import_new(self):
        self.assertEqual(plan(None, self.remote).action, Action.IMPORT)

    def test_export_new(self):
        self.assertEqual(plan(self.local, None).action, Action.EXPORT)

    def test_existing_identity_needs_review_even_same_content(self):
        self.assertEqual(plan(self.local, self.remote).action, Action.LINK_REVIEW)

    def test_import_remote_update(self):
        self.assertEqual(plan(self.local, snapshot("provider-1", "new", "2"), self.base).action, Action.IMPORT)

    def test_export_local_update(self):
        self.assertEqual(plan(snapshot("portal-1", "new", "2"), self.remote, self.base).action, Action.EXPORT)

    def test_no_sync_loop(self):
        self.assertEqual(plan(snapshot("portal-1", "old", "2"), self.remote, self.base).action, Action.NONE)

    def test_both_changed_same_content(self):
        self.assertEqual(plan(snapshot("portal-1", "new", "2"), snapshot("provider-1", "new", "2"), self.base).action, Action.NONE)

    def test_conflict(self):
        self.assertEqual(plan(snapshot("portal-1", "a", "2"), snapshot("provider-1", "b", "2"), self.base).action, Action.CONFLICT)

    def test_missing_no_delete(self):
        for local, remote in ((None, self.remote), (self.local, None), (None, None)):
            self.assertEqual(plan(local, remote, self.base).action, Action.MISSING)

    def test_changed_identity(self):
        self.assertEqual(plan(snapshot("other", "old"), self.remote, self.base).action, Action.LINK_REVIEW)

    def test_direction(self):
        self.assertEqual(plan(self.local, None, direction=Direction.IMPORT).action, Action.BLOCKED)
        self.assertEqual(plan(None, self.remote, direction=Direction.EXPORT).action, Action.BLOCKED)

    def test_unknown_result_needs_reconciliation(self):
        self.assertEqual(plan(self.local, None, outcome_unknown=True).action, Action.UNKNOWN)

    def test_scoped_keys(self):
        scope = Scope("business-a", "sharefile", "folder-a", "file", "local-1")
        key = operation_key(scope, Action.EXPORT, self.local, None)
        self.assertEqual(key, operation_key(scope, Action.EXPORT, self.local, None))
        for other in (Scope("business-b", "sharefile", "folder-a", "file", "local-1"),
                      Scope("business-a", "sharefile", "folder-b", "file", "local-1")):
            self.assertNotEqual(key, operation_key(other, Action.EXPORT, self.local, None))
        self.assertNotEqual(key, operation_key(scope, Action.EXPORT, snapshot("portal-1", "new", "2"), None))

    def test_invalid_baseline(self):
        with self.assertRaises(ValueError):
            Baseline(self.local, snapshot("provider-1", "different"))

    def test_no_key_for_review(self):
        with self.assertRaises(ValueError):
            operation_key(Scope("b", "quickbooks_desktop", "c", "Customer", "l"),
                          Action.CONFLICT, self.local, self.remote)

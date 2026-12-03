import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from release.staging_workflow import run, recovery_status

COMMIT = "a" * 40
CONFIRM = "AUTHORIZE_ISOLATED_STAGING_ONLY"

class Adapter:
    def __init__(self, isolated=True, backup_ok=True, smoke=True, fail=False):
        self.isolated, self.backup_ok, self.smoke, self.fail = isolated, backup_ok, smoke, fail
        self.calls = []

    def assert_isolated(self):
        return self.isolated

    def backup(self):
        self.calls.append("backup")
        return "fake-backup"

    def verify_backup(self, backup):
        return self.backup_ok

    def install(self, package, commit, expected_sha):
        self.calls.append("install")
        if self.fail:
            raise RuntimeError("Simulated install failure")

    def smoke_check(self, commit):
        return self.smoke

class StagingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.package = self.root / "connect.zip"
        files = {"pyproject.toml": b"sample", "abenext_connect/hooks.py": b"sample"}
        manifest = {"app": "abenext_connect", "commit": COMMIT,
                    "classification": "development-only",
                    "files": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()}}
        with zipfile.ZipFile(self.package, "w") as z:
            for name, data in files.items():
                z.writestr(name, data)
            z.writestr("RELEASE-MANIFEST.json", json.dumps(manifest))
        self.sha = hashlib.sha256(self.package.read_bytes()).hexdigest()
        self.log = self.root / ("install-" + COMMIT + ".jsonl")
        self.lock = self.root / "abenext-connect-install.lock"

    def execute(self, adapter, confirmation=CONFIRM):
        return run(self.package, self.sha, COMMIT, self.root, adapter, confirmation=confirmation)

    def test_success_cleans_exact_zip(self):
        other = self.root / "other.zip"
        other.write_bytes(b"preserve")
        sidecar = self.root / "connect.zip.sha256"
        sidecar.write_text(self.sha)
        result = self.execute(Adapter())
        self.assertTrue(result["staging_verified"])
        self.assertFalse(result["production_ready"])
        self.assertFalse(self.package.exists())
        self.assertTrue(other.exists())
        self.assertTrue(sidecar.exists())
        self.assertFalse(self.lock.exists())
        self.assertEqual(recovery_status(self.log)["last_state"], "complete")

    def test_failed_backup_prevents_install(self):
        adapter = Adapter(backup_ok=False)
        with self.assertRaises(RuntimeError):
            self.execute(adapter)
        self.assertEqual(adapter.calls, ["backup"])
        self.assertTrue(self.package.exists())
        self.assertTrue(self.lock.exists())
        self.assertTrue(recovery_status(self.log)["operator_review_required"])

    def test_failed_install_preserves_zip(self):
        with self.assertRaises(RuntimeError):
            self.execute(Adapter(fail=True))
        self.assertTrue(self.package.exists())
        self.assertTrue(self.lock.exists())
        self.assertEqual(recovery_status(self.log)["last_state"], "recovery_required")

    def test_failed_smoke_preserves_zip(self):
        with self.assertRaises(RuntimeError):
            self.execute(Adapter(smoke=False))
        self.assertTrue(self.package.exists())
        self.assertTrue(self.lock.exists())

    def test_denied_isolation_and_confirmation(self):
        for adapter, confirmation in [(Adapter(isolated=False), CONFIRM), (Adapter(), "")]:
            with self.assertRaises(PermissionError):
                self.execute(adapter, confirmation)
            self.assertEqual(adapter.calls, [])
        self.assertFalse(self.log.exists())

    def test_existing_lock_prevents_install(self):
        self.lock.mkdir()
        adapter = Adapter()
        with self.assertRaises(FileExistsError):
            self.execute(adapter)
        self.assertEqual(adapter.calls, [])

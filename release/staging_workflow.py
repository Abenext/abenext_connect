"""Staging orchestration only. Requires an explicit, operator-reviewed bench adapter.

No production adapter is supplied. Never automatically restore a database or
retry a partially applied installation.
"""
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from .install import verify, exclusive_lock, sha

def journal(path, state, **details):
    record = {"state": state, "at": datetime.now(timezone.utc).isoformat(), **details}
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
        handle.flush()
        os.fsync(handle.fileno())

def run(package, expected_sha, commit, workdir, adapter, *, confirmation):
    """Adapter must implement isolated-site proof, backup, install and smoke checks."""
    if confirmation != "AUTHORIZE_ISOLATED_STAGING_ONLY":
        raise PermissionError("Explicit staging authorization required")
    package = Path(package).absolute()
    workdir = Path(workdir).resolve(strict=True)
    if not workdir.is_dir():
        raise ValueError("Expected dedicated working directory")
    if package.suffix != ".zip":
        raise ValueError("Expected ZIP")
    report = verify(package, expected_sha, commit)
    if adapter.assert_isolated() is not True:
        raise PermissionError("Isolation not established")
    with exclusive_lock(workdir):
        log = workdir / ("install-" + commit + ".jsonl")
        with log.open("x"):
            pass
        journal(log, "verified", commit=commit, sha256=expected_sha)
        try:
            backup = adapter.backup()
            if not backup or adapter.verify_backup(backup) is not True:
                raise RuntimeError("Backup verification failed")
            journal(log, "backup_verified")
            verify(package, expected_sha, commit)
            journal(log, "installation_started")
            adapter.install(package, commit, expected_sha)
            journal(log, "installation_returned")
            if adapter.smoke_check(commit) is not True:
                raise RuntimeError("Smoke checks failed")
            journal(log, "staging_verified")
            # Never remove a changed artifact, a symlink, a directory or a
            # different ZIP. Keep checksum sidecar and recovery journal.
            verify(package, expected_sha, commit)
            journal(log, "cleanup_started")
            package.unlink()
            journal(log, "complete")
        except BaseException:
            journal(log, "recovery_required")
            raise
    return {**report, "staging_verified": True, "zip_removed": True,
            "production_ready": False}

def recovery_status(log):
    """Inspect durable history; recovery is deliberately operator controlled."""
    with Path(log).open(encoding="utf-8") as handle:
        records = [json.loads(line) for line in handle if line.strip()]
    if not records:
        raise ValueError("Empty journal")
    return {"last_state": records[-1]["state"],
            "operator_review_required": records[-1]["state"] != "complete",
            "automatic_restore": False}

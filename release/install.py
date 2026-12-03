"""Offline installer preflight. Does not install, migrate, restore or delete ZIPs."""
import argparse
import contextlib
import hashlib
import io
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verify(package, expected_sha, commit):
    if not re.fullmatch(r"[0-9a-f]{64}", expected_sha):
        raise ValueError("Trusted external SHA256 required")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Full expected commit required")
    if package.is_symlink() or not package.is_file():
        raise ValueError("Expected regular ZIP")
    if package.stat().st_size > 128 * 1024 * 1024:
        raise ValueError("ZIP too large")
    data = package.read_bytes()
    if sha(data) != expected_sha:
        raise ValueError("ZIP checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 20000 or sum(x.file_size for x in entries) > 512 * 1024 * 1024:
            raise ValueError("Archive exceeds limits")
        names = set()
        for entry in entries:
            name = entry.filename
            path = PurePosixPath(name)
            if (not name or path.is_absolute() or path.as_posix() != name
                    or ".." in path.parts or "\\" in name or ":" in name
                    or entry.is_dir() or name in names
                    or stat.S_IFMT(entry.external_attr >> 16) not in (0, stat.S_IFREG)):
                raise ValueError("Unsafe or duplicate ZIP member")
            names.add(name)
        manifest = json.loads(archive.read("RELEASE-MANIFEST.json"))
        if (manifest.get("app"), manifest.get("commit"), manifest.get("classification")) != (
                "abenext_connect", commit, "development-only"):
            raise ValueError("Release identity mismatch")
        files = manifest["files"]
        if not isinstance(files, dict) or set(files) != names - {"RELEASE-MANIFEST.json"}:
            raise ValueError("Manifest membership mismatch")
        if not {"pyproject.toml", "abenext_connect/hooks.py"} <= files.keys():
            raise ValueError("Missing app source")
        for name, checksum in files.items():
            if sha(archive.read(name)) != checksum:
                raise ValueError("Member checksum mismatch: " + name)
    return {"commit": commit, "files": len(files), "sha256": expected_sha,
            "classification": "development-only", "installation_permitted": False}

@contextlib.contextmanager
def exclusive_lock(directory):
    """Persistent marker: stale locks require explicit operator review."""
    lock = Path(directory) / "abenext-connect-install.lock"
    lock.mkdir(mode=0o700)
    try:
        yield
    except BaseException:
        # Preserve evidence of an interrupted or failed operation.
        raise
    else:
        lock.rmdir()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.zip, args.sha256, args.commit), indent=2))

if __name__ == "__main__":
    main()

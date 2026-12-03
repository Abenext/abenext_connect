"""Build a development ZIP from an explicit committed Git revision, never the working tree."""
import argparse
import hashlib
import io
import json
import re
import stat
import subprocess
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]

def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args])

def digest(data):
    return hashlib.sha256(data).hexdigest()

def build(root, commit, output):
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("Full lowercase commit SHA required")
    if git(root, "rev-parse", "--verify", commit + "^{commit}").decode().strip() != commit:
        raise ValueError("Commit mismatch")
    remotes = git(root, "remote").decode().splitlines()
    remote_name = "upstream" if "upstream" in remotes else "origin"
    remote = git(root, "remote", "get-url", remote_name).decode().strip()
    if remote not in ("https://github.com/Abenext/abenext_connect.git",
                      "https://github.com/Abenext/abenext_connect",
                      "git@github.com:Abenext/abenext_connect.git"):
        raise ValueError("Expected Abenext Connect upstream/origin")
    raw = git(root, "archive", "--format=zip", commit)
    files = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as source:
        for entry in source.infolist():
            path = PurePosixPath(entry.filename)
            if path.is_absolute() or ".." in path.parts or "\\" in entry.filename:
                raise ValueError("Unsafe archive member")
            if entry.is_dir():
                continue
            mode = entry.external_attr >> 16
            if stat.S_IFMT(mode) not in (0, stat.S_IFREG):
                raise ValueError("Nonregular archive member")
            if entry.filename in files or entry.filename == "RELEASE-MANIFEST.json":
                raise ValueError("Duplicate or reserved archive member")
            files[entry.filename] = source.read(entry)
    if not {"pyproject.toml", "abenext_connect/hooks.py"} <= files.keys():
        raise ValueError("Missing application source")
    manifest = {"app": "abenext_connect", "commit": commit,
                "classification": "development-only",
                "files": {name: digest(data) for name, data in sorted(files.items())}}
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for name, data in sorted(files.items()):
            target.writestr(name, data)
        target.writestr("RELEASE-MANIFEST.json", json.dumps(manifest, sort_keys=True, indent=2))
    payload = buffer.getvalue()
    output = Path(output)
    if output.suffix != ".zip":
        raise ValueError("Output must end in .zip")
    checksum = output.with_name(output.name + ".sha256")
    if output.exists() or checksum.exists():
        raise FileExistsError("Refusing to overwrite release artifacts")
    with output.open("xb") as handle:
        handle.write(payload)
    with checksum.open("x") as handle:
        handle.write(digest(payload) + "  " + output.name + "\n")
    return {"commit": commit, "sha256": digest(payload), "files": len(files),
            "classification": "development-only"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(build(ROOT, args.commit, args.output), indent=2))

if __name__ == "__main__":
    main()

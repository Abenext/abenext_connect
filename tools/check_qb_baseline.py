"""Read-only comparison against the pinned master audit; never imports legacy code."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath


def classify(root, entry):
    path = PurePosixPath(entry["path"])
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("Unsafe reference path")
    candidate = root
    for part in path.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            return "unsafe", None
    if not candidate.exists():
        return ("before" if entry["before"] is None else "missing"), None
    if not candidate.is_file():
        return "unsafe", None
    digest = hashlib.sha256(candidate.read_bytes()).hexdigest()
    if digest == entry["after"]:
        return "after", digest
    if digest == entry["before"]:
        return "before", digest
    return "modified", digest


def report(root, manifest):
    rows = []
    for entry in manifest["files"]:
        state, digest = classify(root, entry)
        rows.append({"path": entry["path"], "state": state, "sha256": digest})
    states = {row["state"] for row in rows}
    overall = ("before" if states == {"before"} else
               "after" if states == {"after"} else "mixed_or_unknown")
    return {"master_commit": manifest["master_commit"], "overall": overall, "files": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    args = parser.parse_args()
    if not args.source.is_dir():
        parser.error("Source directory does not exist")
    root = args.source.resolve(strict=True)
    manifest = json.loads(Path(__file__).with_name("qb_baseline.json").read_text())
    result = report(root, manifest)
    print(json.dumps(result, indent=2))
    return 2 if result["overall"] == "mixed_or_unknown" else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Conservative fresh-install collision check against an administrator inventory."""
import argparse
import json
from pathlib import Path

def normalize(name):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Expected nonempty name")
    return name.strip().casefold()

def check(inventory, manifest):
    conflicts = []
    for kind in ("doctypes", "modules", "roles"):
        existing = {}
        for row in inventory[kind]:
            name = row if kind == "roles" else row["name"]
            existing.setdefault(normalize(name), []).append(name)
        seen = set()
        for name in manifest[kind]:
            key = normalize(name)
            if key in seen:
                raise ValueError("Duplicate planned name: " + name)
            seen.add(key)
            if key in existing:
                conflicts.append({"kind": kind, "planned": name,
                                  "existing": existing[key]})
    return {"status": "blocked" if conflicts else "no_name_collisions",
            "conflicts": conflicts,
            "limitations": ["Fresh installs only; upgrades require ownership checks",
                            "Routes, hooks and database tables require separate checks"]}

def manifest_from_source(root):
    """Derive names from shipped schema; never import Frappe."""
    app = Path(root) / "abenext_connect"
    modules = [line.strip() for line in (app / "modules.txt").read_text().splitlines()
               if line.strip()]
    schemas = [json.loads(p.read_text()) for p in
               sorted((app / "abenext_connect" / "doctype").glob("*/*.json"))]
    if not schemas:
        raise ValueError("No shipped DocType schemas found")
    roles = set()
    for path in sorted((app / "fixtures").glob("*.json")):
        rows = json.loads(path.read_text())
        if not isinstance(rows, list):
            raise ValueError("Invalid fixture format: " + path.name)
        for row in rows:
            if row.get("doctype") == "Role":
                roles.add(row["name"])
    return {"doctypes": [row["name"] for row in schemas],
            "modules": modules, "roles": sorted(roles)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--manifest", type=Path)
    group.add_argument("--source", type=Path)
    args = parser.parse_args()
    manifest = (json.loads(args.manifest.read_text()) if args.manifest
                else manifest_from_source(args.source))
    result = check(json.loads(args.inventory.read_text()), manifest)
    print(json.dumps(result, indent=2))
    return 2 if result["conflicts"] else 0

if __name__ == "__main__":
    raise SystemExit(main())

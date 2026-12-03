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

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    result = check(json.loads(args.inventory.read_text()),
                   json.loads(args.manifest.read_text()))
    print(json.dumps(result, indent=2))
    return 2 if result["conflicts"] else 0

if __name__ == "__main__":
    raise SystemExit(main())

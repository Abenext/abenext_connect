"""Read-only checkout validation. No database, provider or entitlement changes."""
import ast
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "abenext_connect"
ASSET = re.compile(r'(?:src|href)=["\']/assets/abenext_connect/([^?"\']+)')

def main():
    errors = []
    endpoints = []
    guest = []
    py_files = sorted(APP.rglob("*.py")) + sorted((ROOT/"tests").rglob("*.py")) + sorted((ROOT/"tools").rglob("*.py"))
    for path in py_files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            compile(tree, str(path), "exec")
            if path.is_relative_to(APP):
                for fn in tree.body:
                    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        continue
                    for dec in fn.decorator_list:
                        call = dec if isinstance(dec, ast.Call) else None
                        name = call.func if call else dec
                        if not isinstance(name, ast.Attribute) or name.attr != "whitelist":
                            continue
                        ident = str(path.relative_to(ROOT)) + ":" + fn.name
                        endpoints.append(ident)
                        if call and any(k.arg == "allow_guest" and isinstance(k.value, ast.Constant) and k.value.value is True for k in call.keywords):
                            guest.append(ident)
        except (SyntaxError, UnicodeError, OSError) as exc:
            errors.append(str(exc))
    schemas = sorted(APP.glob("abenext_connect/doctype/*/*.json"))
    names = set()
    for path in schemas:
        try:
            schema = json.loads(path.read_text(encoding="utf-8"))
            name = schema["name"]
            fields = [f["fieldname"] for f in schema.get("fields", [])]
            order = schema.get("field_order", [])
            if name in names or len(fields) != len(set(fields)) or len(order) != len(set(order)) or set(order)-set(fields):
                raise ValueError("duplicate name/field or invalid field order")
            names.add(name)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            errors.append(str(path.relative_to(ROOT))+": "+str(exc))
    templates = sorted(APP.rglob("*.html"))
    refs = set()
    for path in templates:
        for ref in ASSET.findall(path.read_text(encoding="utf-8")):
            refs.add(ref)
            asset = APP/"public"/ref
            if not asset.is_file():
                errors.append(str(path.relative_to(ROOT))+": missing asset "+ref)
    js_files = sorted((APP/"public").rglob("*.js"))
    node = shutil.which("node")
    if not node:
        errors.append("Node.js is required for JavaScript syntax verification")
    else:
        for path in js_files:
            result = subprocess.run([node, "--check", str(path)], capture_output=True, text=True)
            if result.returncode:
                errors.append(str(path.relative_to(ROOT))+": "+result.stderr.strip())
    print(f"Python files: {len(py_files)} | DocTypes: {len(schemas)} | Templates: {len(templates)} | Asset references: {len(refs)} | JavaScript files: {len(js_files)}")
    print(f"Whitelisted API inventory: {len(endpoints)}; explicit guest endpoints: {len(guest)}")
    for name in guest:
        print("Guest endpoint (manual authorization review required): "+name)
    for error in errors:
        print("FAIL: "+error, file=sys.stderr)
    print("Static verification: "+("FAIL" if errors else "PASS")+" (not runtime security or deployment approval)")
    return int(bool(errors))

if __name__ == "__main__":
    raise SystemExit(main())

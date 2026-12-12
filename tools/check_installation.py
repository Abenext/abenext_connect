"""Offline source/wheel install audit; never opens a database or network."""
import argparse
import ast
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
PACKAGE="abenext_connect"

def source(root=ROOT):
    app=root/PACKAGE
    schemas={}
    errors=[]
    required={"abenext_connect/hooks.py","abenext_connect/modules.txt","abenext_connect/patches.txt","abenext_connect/__init__.py"}
    for path in sorted((app/"abenext_connect/doctype").glob("*/*.json")):
        row=json.loads(path.read_text())
        name=row.get("name")
        if not name or name in schemas:errors.append("Duplicate or missing schema name: "+path.name)
        schemas[name]=row
        for sibling in (path,path.with_suffix(".py"),path.parent/"__init__.py"):
            required.add(sibling.relative_to(root).as_posix())
        if row.get("module")!="Abenext Connect":errors.append("Unexpected module: "+path.name)
        fields=[field["fieldname"] for field in row.get("fields",[])]
        if len(fields)!=len(set(fields)):errors.append("Duplicate schema fields: "+path.name)
        if set(fields)!=set(row.get("field_order",[])):errors.append("Field order mismatch: "+path.name)
    for name,row in schemas.items():
        for field in row.get("fields",[]):
            target=field.get("options")
            if field.get("fieldtype") in ("Link","Table","Table MultiSelect") and isinstance(target,str) and target.startswith("Abenext Connect ") and target not in schemas:
                errors.append("Missing local link target: "+name+" / "+field["fieldname"]+" -> "+target)
    for page in sorted((app/"www").glob("*.html")):
        controller=page.with_name(page.stem.replace("-","_")+".py")
        required.update(x.relative_to(root).as_posix() for x in (page,controller))
        if controller.is_file():
            module=ast.parse(controller.read_text())
            if not any(isinstance(node,ast.FunctionDef) and node.name=="get_context" for node in module.body):
                errors.append("Missing get_context: "+controller.name)
    for path in (app/"licensing_v2"/"schemas").glob("*.schema.json"):
        required.add(path.relative_to(root).as_posix())
    required.add("abenext_connect/licensing_v2/registry.json")
    for folder in ("templates","public"):
        for path in (app/folder).rglob("*"):
            if path.is_file():required.add(path.relative_to(root).as_posix())
    for path in sorted(required):
        if not (root/path).is_file():errors.append("Missing file: "+path)
    return {"doc_types":len(schemas),"pages":len(list((app/"www").glob("*.html"))),"required":sorted(required),"errors":errors}

def wheel(path,required):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)):raise ValueError("Duplicate wheel entries")
        if any(n.startswith("/") or ".." in Path(n).parts for n in names):raise ValueError("Unsafe wheel path")
        missing=sorted(set(required)-set(names))
        bad=z.testzip()
        return ["Wheel missing "+n for n in missing]+(["Corrupt wheel member: "+bad] if bad else [])

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--wheel",type=Path)
    args=parser.parse_args()
    result=source()
    if args.wheel:result["errors"].extend(wheel(args.wheel,result["required"]))
    print(json.dumps({k:v for k,v in result.items() if k!="required"},indent=2))
    return 1 if result["errors"] else 0

if __name__=="__main__":raise SystemExit(main())

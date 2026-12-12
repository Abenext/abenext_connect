import json
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

SCHEMAS = {p.name.split(".")[0]:json.loads(p.read_text(encoding="utf-8"))
           for p in Path(__file__).with_name("schemas").glob("*.schema.json")}
REGISTRY = Registry().with_resources((s["$id"],Resource.from_contents(s)) for s in SCHEMAS.values())


def validate(name, value):
    Draft202012Validator(SCHEMAS[name],registry=REGISTRY,format_checker=FormatChecker()).validate(value)
    return value

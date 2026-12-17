"""JSON Schema (draft 2020-12) validation for Belie artifacts."""
from __future__ import annotations

import json
from functools import lru_cache

from jsonschema import Draft202012Validator

from . import ROOT

SCHEMA_DIR = ROOT / "schemas"
SCHEMA_NAMES = ("incident-record", "guardrail-node", "verdict", "forge-report")


class SchemaError(ValueError):
    pass


@lru_cache(maxsize=None)
def validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def errors(name: str, obj: object) -> list[str]:
    errs = sorted(validator(name).iter_errors(obj), key=lambda e: [str(p) for p in e.absolute_path])
    return ["/".join(str(p) for p in e.absolute_path) + ": " + e.message for e in errs]


def validate(name: str, obj: object) -> None:
    errs = errors(name, obj)
    if errs:
        raise SchemaError(f"{name}: " + "; ".join(errs[:5]))

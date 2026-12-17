"""Thin wrapper over cel-python (pure-Python CEL). Any CEL error surfaces as CelError."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import celpy
from celpy import celtypes

_ENV = celpy.Environment()


class CelError(Exception):
    pass


@lru_cache(maxsize=1024)
def _program(expr: str):
    try:
        return _ENV.program(_ENV.compile(expr))
    except Exception as exc:  # parse/compile errors
        raise CelError(f"compile: {exc}") from exc


def _to_py(v: Any) -> Any:
    if isinstance(v, celtypes.BoolType):
        return bool(v)
    if isinstance(v, (celtypes.IntType, celtypes.UintType)):
        return int(v)
    if isinstance(v, celtypes.DoubleType):
        return float(v)
    if isinstance(v, celtypes.StringType):
        return str(v)
    if isinstance(v, celtypes.ListType):
        return [_to_py(x) for x in v]
    if isinstance(v, celtypes.MapType):
        return {str(k): _to_py(x) for k, x in v.items()}
    return v


def evaluate(expr: str, activation: dict) -> Any:
    prg = _program(expr)
    try:
        out = prg.evaluate(celpy.json_to_cel(activation))
    except Exception as exc:
        raise CelError(f"{type(exc).__name__}: {exc}") from exc
    if isinstance(out, celpy.evaluation.CELEvalError):
        raise CelError(str(out))
    return _to_py(out)

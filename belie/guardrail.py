"""Guardrail evaluation with a tri-state verdict: PASS | BLOCK | CANNOT_EVALUATE.

Contract: a guardrail never returns PASS unless every declared input is present, non-null,
correctly typed and (if max_age_hours is set) fresh, AND the CEL expression returned exactly true.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from .cel import CelError, evaluate
from .util import get_path, parse_ts, sha256_hex

PASS, BLOCK, CANNOT_EVALUATE = "PASS", "BLOCK", "CANNOT_EVALUATE"


def guardrail_ref(node: dict) -> str:
    return f"{node['node_id']}@{node['version']}"


def content_hash(node: dict) -> str:
    """Hash of the proven content: excludes lifecycle fields that change on embed/supersede."""
    body = {k: v for k, v in node.items() if k not in ("status", "superseded_by")}
    body["lineage"] = {k: v for k, v in node["lineage"].items() if k != "forge_report_hash"}
    return sha256_hex(body)


def _type_ok(t: str, v: Any) -> bool:
    if t == "string":
        return isinstance(v, str)
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "timestamp":
        return parse_ts(v) is not None
    if t == "string_array":
        return isinstance(v, list) and all(isinstance(x, str) for x in v)
    raise ValueError(f"unknown declared type {t!r}")


def check_inputs(node: dict, activation: dict) -> list[dict]:
    problems: list[dict] = []
    found, now_raw = get_path(activation, "now")
    now = parse_ts(now_raw) if found else None
    if not found:
        problems.append({"path": "now", "problem": "MISSING_INPUT"})
    elif now is None:
        problems.append({"path": "now", "problem": "TYPE_MISMATCH"})
    for req in node["constraint"]["requires"]:
        path = req["path"]
        found, v = get_path(activation, path)
        if not found:
            problems.append({"path": path, "problem": "MISSING_INPUT"})
        elif v is None:
            problems.append({"path": path, "problem": "NULL_INPUT"})
        elif not _type_ok(req["type"], v):
            problems.append({"path": path, "problem": "TYPE_MISMATCH"})
        elif req.get("max_age_hours") is not None and now is not None:
            if now - parse_ts(v) > timedelta(hours=req["max_age_hours"]):
                problems.append({"path": path, "problem": "STALE_INPUT"})
    return problems


def evaluate_guardrail(node: dict, activation: dict) -> dict:
    problems = check_inputs(node, activation)
    detail = None
    if problems:
        verdict, reasons = CANNOT_EVALUATE, sorted({p["problem"] for p in problems})
    else:
        try:
            out = evaluate(node["constraint"]["pass_when"], activation)
        except CelError as exc:
            verdict, reasons, detail = CANNOT_EVALUATE, ["EVAL_ERROR"], str(exc)[:300]
        else:
            if not isinstance(out, bool):
                verdict, reasons, detail = CANNOT_EVALUATE, ["NON_BOOLEAN_RESULT"], f"got {type(out).__name__}"
            elif out:
                verdict, reasons = PASS, []
            else:
                verdict, reasons = BLOCK, ["CONSTRAINT_FALSE"]
    return {
        "guardrail_id": guardrail_ref(node),
        "verdict": verdict,
        "reason_codes": reasons,
        "input_problems": problems,
        "detail": detail,
        "route": "proceed" if verdict == PASS else node["on_verdict"][verdict],
        "input_hash": sha256_hex(activation),
    }

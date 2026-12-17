"""Compile a taxonomy playbook's guardrail_template into a candidate guardrail node."""
from __future__ import annotations

import json
import re
from typing import Any

from ..util import get_path, set_path

_PH = re.compile(r"\{\{\s*([a-z_]+)(\|json)?\s*\}\}")


def render(obj: Any, params: dict) -> Any:
    if isinstance(obj, str):
        whole = _PH.fullmatch(obj)
        if whole and not whole.group(2):
            return params[whole.group(1)]  # keep native type
        return _PH.sub(lambda m: json.dumps(params[m.group(1)]) if m.group(2) else str(params[m.group(1)]), obj)
    if isinstance(obj, dict):
        return {k: render(v, params) for k, v in obj.items()}
    if isinstance(obj, list):
        return [render(v, params) for v in obj]
    return obj


def compile_guardrail(incident: dict, classification: dict, tax_class: dict, owner: str, created_at: str) -> dict:
    params = dict(classification["bindings"])
    params["action_type"] = incident["action_taken"]["action_type"]
    t = render(tax_class["playbook"]["guardrail_template"], params)
    return {
        "node_id": t["node_id"],
        "node_type": "guardrail",
        "version": "1.0.0",
        "status": "candidate",
        "owner": owner,
        "created_at": created_at,
        "guardrail_kind": t["guardrail_kind"],
        "applies_to": t["applies_to"],
        "constraint": t["constraint"],
        "on_verdict": t["on_verdict"],
        "replay": t["replay"],
        "lineage": {
            "incident_id": incident["incident_id"],
            "decision_id": incident["decision_id"],
            "failure_class": tax_class["id"],
            "playbook_id": tax_class["playbook"]["id"],
            "playbook_version": tax_class["playbook"]["version"],
            "forge_report_hash": None,
            "origin_incident_ids": [incident["incident_id"]],
            "supersedes": None,
        },
        "superseded_by": None,
    }


def build_activation(node: dict, incident: dict) -> dict:
    """Rebuild guardrail inputs from an incident record via node.replay. Missing sources stay missing."""
    sel = node["replay"]["select"]
    roots: dict[str, Any] = {"incident": incident}
    reads = incident["context_snapshot"]["reads"]
    if "read_node_id" in sel:
        roots["read"] = next((r for r in reads if r["node_id"] == sel["read_node_id"]), None)
    if "tool_id" in sel:
        roots["call"] = next((c for c in incident["action_taken"]["tool_calls"] if c["tool_id"] == sel["tool_id"]), None)
    if "threshold_node_id" in sel:
        roots["threshold"] = next(
            (t for t in incident["belief_state"]["thresholds"] if t["node_id"] == sel["threshold_node_id"]), None
        )
    act: dict = {}
    for target, src in node["replay"]["input_map"].items():
        if src.startswith("const:"):
            set_path(act, target, src[len("const:"):])
            continue
        found, value = get_path(roots, src)
        if found:
            set_path(act, target, value)
    return act

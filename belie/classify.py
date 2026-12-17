"""CLASSIFY: deterministic match of an incident record against taxonomy/*.yaml (CEL triggers)."""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

import yaml

from . import ROOT
from .cel import CelError, evaluate

CLASSIFIER_VERSION = "1.0.0"
TAXONOMY_DIR = ROOT / "taxonomy"
UNCLASSIFIED = "unclassified"


def load_taxonomy(directory: Path = TAXONOMY_DIR) -> list[dict]:
    classes = [yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(directory.glob("*.yaml"))]
    precs = [c["precedence"] for c in classes]
    if len(set(precs)) != len(precs):
        raise ValueError("taxonomy: duplicate precedence values")
    return sorted(classes, key=lambda c: c["precedence"])


def classify(incident: dict, flagged_decision_ids: Iterable[str] = (), taxonomy: list[dict] | None = None) -> dict:
    taxonomy = load_taxonomy() if taxonomy is None else taxonomy
    activation = {"incident": incident, "ledger": {"flagged_decision_ids": sorted(set(flagged_decision_ids))}}
    matched: list[dict] = []
    rule_errors: list[dict] = []
    for cls in taxonomy:
        try:
            hit = evaluate(cls["trigger"]["cel"], activation)
        except CelError as exc:
            rule_errors.append({"class_id": cls["id"], "precedence": cls["precedence"], "error": str(exc)[:200]})
            continue
        if hit is True:
            matched.append(cls)

    base = {
        "classifier_version": CLASSIFIER_VERSION,
        "rule_errors": [{"class_id": e["class_id"], "error": e["error"]} for e in rule_errors],
    }
    if not matched:
        return base | {
            "failure_class": UNCLASSIFIED,
            "secondary_classes": [],
            "also_remediate": [],
            "confidence": "provisional" if rule_errors else "definite",
            "bindings": {},
            "playbook": None,
            "route": "hitl_triage",
        }
    primary = matched[0]
    masked = [e for e in rule_errors if e["precedence"] < primary["precedence"]]
    bindings = {k: evaluate(expr, activation) for k, expr in primary["trigger"].get("bind", {}).items()}
    confidence = "provisional" if masked else "definite"
    return base | {
        "failure_class": primary["id"],
        "secondary_classes": [c["id"] for c in matched[1:]],
        "also_remediate": [c["id"] for c in matched[1:] if c.get("always_remediate")],
        "confidence": confidence,
        "bindings": bindings,
        "playbook": {"id": primary["playbook"]["id"], "version": primary["playbook"]["version"]},
        "route": "playbook" if confidence == "definite" else "hitl_confirm",
    }


def to_record(result: dict) -> dict:
    """The subset persisted in incident.classification."""
    return {
        "classifier_version": result["classifier_version"],
        "secondary_classes": result["secondary_classes"],
        "confidence": result["confidence"],
        "rule_errors": result["rule_errors"],
    }

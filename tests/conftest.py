from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "demo"))

DEMO = ROOT / "demo"
UPSTREAM = "DEC-20261211-0000911"


@pytest.fixture
def stale_incident() -> dict:
    return json.loads((DEMO / "stale_income" / "incident.json").read_text(encoding="utf-8"))


@pytest.fixture
def corpus() -> dict:
    return json.loads((DEMO / "stale_income" / "known_good_corpus.json").read_text(encoding="utf-8"))


def in_sync(inc: dict) -> dict:
    inc = copy.deepcopy(inc)
    for r in inc["context_snapshot"]["reads"]:
        r["source"]["watermark_version"] = r["source"]["record_version"]
    return inc


@pytest.fixture
def schema_drift_incident() -> dict:
    return json.loads((DEMO / "schema_drift" / "incident.json").read_text(encoding="utf-8"))


@pytest.fixture
def class_fixtures(stale_incident, schema_drift_incident) -> dict:
    base = in_sync(stale_incident)

    over = copy.deepcopy(base)
    over["action_taken"]["action_type"] = "loan.prequalify"
    over["action_taken"]["tool_calls"].append(
        {"tool_id": "bureau.pull", "scopes_used": ["bureau:pull:hard"], "scopes_required": ["bureau:pull:soft"]})

    thr = copy.deepcopy(base)
    thr["belief_state"]["thresholds"][0].update({"limit_believed": 0.55, "observed_value": 0.53})

    cas = copy.deepcopy(base)
    cas["lineage"]["upstream_decision_ids"] = [UPSTREAM]
    cas["context_snapshot"]["reads"].append({
        "node_id": "out:doc_extract.monthly_income", "node_type": "agent_output", "node_version": "1.0.0",
        "entity_ref": "case_7f3a9c21e4b05d18", "value": 180000, "value_type": "integer",
        "read_at": "2026-12-11T06:42:08Z", "node_status_at_read": "active",
        "freshness": {"as_of": "2026-12-11T06:40:00Z", "sla_hours": 24},
        "source": {"system": "sys.agent_ledger", "record_version": UPSTREAM, "watermark_version": None, "watermark_at": None},
        "produced_by_decision_id": UPSTREAM})

    return {
        "stale_context": (stale_incident, []),
        "schema_drift": (schema_drift_incident, []),
        "overprivileged_call": (over, []),
        "threshold_violation": (thr, []),
        "cascade": (cas, [UPSTREAM]),
        "unclassified": (base, []),
    }

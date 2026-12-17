"""Toy, deterministic stand-ins for the source system and the DecisionAgent (fictional data)."""
from __future__ import annotations

from belie.fabric import ContextFabric
from belie.guardrail import PASS, evaluate_guardrail

INCOME = "feat:applicant.monthly_income"
EMI = "feat:applicant.existing_emi_total"
FOIR_MAX = "policy:foir_max"
CASE = "case_7f3a9c21e4b05d18"


class SourceSystem:
    """Income verification system of record: versioned records plus a watermark feed."""

    def __init__(self) -> None:
        self.records: dict[tuple[str, str], list[dict]] = {}
        self.watermark_feed_up = True

    def publish(self, node_id: str, entity_ref: str, value, version: str, at: str) -> None:
        self.records.setdefault((node_id, entity_ref), []).append({"value": value, "version": version, "at": at})

    def latest(self, node_id: str, entity_ref: str) -> dict:
        return self.records[(node_id, entity_ref)][-1]

    def watermark(self, node_id: str, entity_ref: str, now: str) -> dict:
        if not self.watermark_feed_up:
            return {"version": None, "at": None}
        return {"version": self.latest(node_id, entity_ref)["version"], "at": now}


def build_world() -> tuple[ContextFabric, SourceSystem]:
    """State on 2026-12-11: fabric holds r3 (80000); source published r4 (60000) on 2026-11-20."""
    fabric, src = ContextFabric(), SourceSystem()
    fabric.define(INCOME, "feature", "2.1.0", 720, "team.credit_features", "sys.income_verification")
    fabric.define(EMI, "feature", "1.4.0", 720, "team.credit_features", "sys.bureau_tradelines")
    fabric.define(FOIR_MAX, "policy_param", "3.0.0", 8760, "team.credit_policy", "sys.credit_policy")
    src.publish(INCOME, CASE, 80000, "r3", "2026-10-28T09:15:00Z")
    fabric.put_value(INCOME, CASE, 80000, "2026-11-14T09:15:00Z", "r3")
    src.publish(INCOME, CASE, 60000, "r4", "2026-11-20T10:00:00Z")   # fabric sync missed this
    fabric.put_value(EMI, CASE, 25000, "2026-12-10T22:00:00Z", "r7")
    fabric.put_value(FOIR_MAX, None, 0.5, "2026-10-01T00:00:00Z", "p12")
    return fabric, src


def envelope(fabric: ContextFabric, src: SourceSystem, node_id: str, entity_ref: str, now: str) -> dict:
    """Runtime adapter: the same activation shape the guardrail's replay.input_map produces."""
    v = fabric.value(node_id, entity_ref)
    wm = src.watermark(node_id, entity_ref, now)
    return {"now": now, "node": {"as_of": v["as_of"], "source_record_version": v["record_version"]},
            "source": {"watermark_version": wm["version"], "watermark_at": wm["at"]}}


def refresh_from_source(fabric: ContextFabric, src: SourceSystem, node_id: str, entity_ref: str, now: str) -> None:
    rec = src.latest(node_id, entity_ref)
    fabric.put_value(node_id, entity_ref, rec["value"], now, rec["version"])


def decide(fabric: ContextFabric, src: SourceSystem, now: str, proposed_emi: int = 12000, enforce: bool = True) -> dict:
    """DecisionAgent (toy underwriting agent). Pre-action hook evaluates applicable guardrails before any final action."""
    checks = []
    if enforce:
        for g in fabric.guardrails_for("loan.approve", node_ids=[INCOME, EMI, FOIR_MAX]):
            nid = g["applies_to"]["node_ids"][0]
            v = evaluate_guardrail(g, envelope(fabric, src, nid, CASE, now))
            checks.append(v)
            if v["verdict"] != PASS:
                return {"verdict": "hold", "route": v["route"], "checks": checks}
    income = fabric.value(INCOME, CASE)["value"]
    emi = fabric.value(EMI, CASE)["value"]
    foir_max = fabric.value(FOIR_MAX, None)["value"]
    foir = round((emi + proposed_emi) / income, 4)
    return {"verdict": "approve" if foir <= foir_max else "refer", "income_used": income, "foir": foir,
            "foir_max": foir_max, "checks": checks}

import copy

import pytest

from belie.classify import classify, load_taxonomy
from belie.fabric import ContextFabric, FabricError
from belie.forge.compile import compile_guardrail
from belie.forge.gate import run_gate
from belie.guardrail import guardrail_ref

TAX = {c["id"]: c for c in load_taxonomy()}


@pytest.fixture
def promoted(stale_incident, corpus):
    res = classify(stale_incident)
    g = compile_guardrail(stale_incident, res, TAX["stale_context"], "team.credit_features", "2026-12-12T12:05:00Z")
    return g, run_gate(g, [stale_incident], corpus)


def test_embed_and_lookup(promoted):
    g, rep = promoted
    fab = ContextFabric()
    node = fab.embed_guardrail(g, rep)
    assert node["status"] == "active" and node["lineage"]["forge_report_hash"] == rep["report_hash"]
    assert fab.guardrails_for("loan.approve", ["feat:applicant.monthly_income"]) == [node]
    assert fab.guardrails_for("loan.disburse", ["feat:applicant.monthly_income"]) == []
    assert fab.guardrails_for("loan.approve", ["feat:other"]) == []


def test_immutable_same_version(promoted):
    g, rep = promoted
    fab = ContextFabric()
    fab.embed_guardrail(g, rep)
    with pytest.raises(FabricError):
        fab.embed_guardrail(g, rep)


def test_tampered_content_rejected(promoted):
    g, rep = promoted
    g2 = copy.deepcopy(g)
    g2["constraint"]["pass_when"] = "true"
    with pytest.raises(FabricError):
        ContextFabric().embed_guardrail(g2, rep)


def test_rejected_report_cannot_embed(promoted):
    g, rep = promoted
    bad = dict(rep, decision="REJECT")
    with pytest.raises(FabricError):
        ContextFabric().embed_guardrail(g, bad)


def test_supersede(promoted, stale_incident, corpus):
    g, rep = promoted
    fab = ContextFabric()
    v1 = fab.embed_guardrail(g, rep)
    g2 = copy.deepcopy(g)
    g2["version"] = "1.1.0"
    g2["lineage"]["supersedes"] = guardrail_ref(v1)
    rep2 = run_gate(g2, [stale_incident], corpus)
    v2 = fab.embed_guardrail(g2, rep2)
    assert v1["status"] == "superseded" and v1["superseded_by"] == guardrail_ref(v2)
    assert fab.guardrails_for("loan.approve", ["feat:applicant.monthly_income"]) == [v2]


def test_supersede_must_carry_origin_incidents(promoted, stale_incident, corpus):
    g, rep = promoted
    fab = ContextFabric()
    v1 = fab.embed_guardrail(g, rep)
    g2 = copy.deepcopy(g)
    g2["version"] = "2.0.0"
    g2["lineage"]["supersedes"] = guardrail_ref(v1)
    g2["lineage"]["origin_incident_ids"] = ["INC-20261213-0001"]
    with pytest.raises(FabricError):
        fab.embed_guardrail(g2, run_gate(g2, [stale_incident], corpus))

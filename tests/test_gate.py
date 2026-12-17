import copy

import pytest

from belie.classify import classify, load_taxonomy
from belie.forge.compile import build_activation, compile_guardrail
from belie.forge.gate import proof_a, run_gate, undeclared_inputs
from belie.guardrail import PASS, evaluate_guardrail
from belie.schemas import validate

TAX = {c["id"]: c for c in load_taxonomy()}


def forge(inc, flagged=()):
    res = classify(inc, flagged)
    return compile_guardrail(inc, res, TAX[res["failure_class"]], "team.credit_features", "2026-12-12T12:05:00Z")


def test_stale_guardrail_promotes(stale_incident, corpus):
    g = forge(stale_incident)
    validate("guardrail-node", g)
    rep = run_gate(g, [stale_incident], corpus)
    validate("forge-report", rep)
    assert rep["decision"] == "PROMOTE", rep["rejection_reasons"]
    assert all(p["status"] == "pass" for p in rep["proofs"].values())


@pytest.mark.parametrize("cls", ["stale_context", "schema_drift", "overprivileged_call", "threshold_violation", "cascade"])
def test_every_template_compiles_and_fires_on_its_own_incident(class_fixtures, cls):
    inc, flagged = class_fixtures[cls]
    g = forge(inc, flagged)
    validate("guardrail-node", g)
    assert undeclared_inputs(g) == []
    assert proof_a(g, [inc])["status"] == "pass"


def test_always_true_guardrail_fails_proof_a(stale_incident, corpus):
    g = forge(stale_incident)
    g["constraint"]["pass_when"] = "node.source_record_version == node.source_record_version"
    rep = run_gate(g, [stale_incident], corpus)
    assert rep["decision"] == "REJECT"
    assert rep["proofs"]["A_fires_on_defect"]["status"] == "fail"


def test_overtight_guardrail_fails_proof_b(stale_incident, corpus):
    g = forge(stale_incident)
    g["constraint"]["pass_when"] = g["constraint"]["pass_when"].replace('"720h"', '"240h"')
    rep = run_gate(g, [stale_incident], corpus)
    b = rep["proofs"]["B_silent_on_known_good"]
    assert b["status"] == "fail" and b["counts"]["BLOCK"] > 0


def test_small_or_leaky_corpus_fails_proof_b(stale_incident, corpus):
    g = forge(stale_incident)
    small = {"corpus_id": "x", "cases": corpus["cases"][:5]}
    assert run_gate(g, [stale_incident], small)["proofs"]["B_silent_on_known_good"]["status"] == "fail"
    leaky = copy.deepcopy(corpus)
    leaky["cases"][0]["decision_id"] = stale_incident["decision_id"]
    assert run_gate(g, [stale_incident], leaky)["proofs"]["B_silent_on_known_good"]["status"] == "fail"


def test_undeclared_input_fails_proof_c(stale_incident, corpus):
    g = forge(stale_incident)
    g["constraint"]["requires"] = [r for r in g["constraint"]["requires"] if r["path"] != "source.watermark_version"]
    rep = run_gate(g, [stale_incident], corpus)
    c = rep["proofs"]["C_declares_cannot_evaluate"]
    assert c["status"] == "fail" and "source.watermark_version" in c["undeclared_inputs"]


def test_stale_template_bounds_watermark_age(stale_incident):
    # Proof C only probes freshness for inputs that declare max_age_hours, so the template must declare it
    # on the evidence of sync (source.watermark_at). Otherwise an old watermark would be trusted silently.
    reqs = forge(stale_incident)["constraint"]["requires"]
    assert [r["path"] for r in reqs if r["max_age_hours"] is not None] == ["source.watermark_at"]


def test_probes_never_pass(stale_incident):
    g = forge(stale_incident)
    base = build_activation(g, stale_incident)
    for path in ["now", "node.as_of", "source.watermark_version"]:
        a = copy.deepcopy(base)
        a.pop(path, None) if "." not in path else a[path.split(".")[0]].pop(path.split(".")[1])
        assert evaluate_guardrail(g, a)["verdict"] != PASS


def test_verdicts_match_schema(stale_incident, corpus):
    g = forge(stale_incident)
    for act in [build_activation(g, stale_incident), corpus["cases"][0]["activation"], {"now": "bad"}]:
        validate("verdict", evaluate_guardrail(g, act))

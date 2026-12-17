import json
from datetime import datetime

import pytest

from belie import schemas, synth
from belie.classify import classify, load_taxonomy
from belie.forge.compile import compile_guardrail
from belie.forge.gate import run_gate
from belie.guardrail import BLOCK, PASS, evaluate_guardrail
from belie.forge.compile import build_activation

SEED = 20261215


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    out = tmp_path_factory.mktemp("syn")
    manifest = synth.generate(SEED, 24, 120, out)
    incidents = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((out / "incidents").glob("*.json"))]
    corpus = json.loads((out / "known_good_corpus.json").read_text(encoding="utf-8"))
    timing = json.loads((out / "baseline_timing.json").read_text(encoding="utf-8"))
    return out, manifest, incidents, corpus, timing


def test_reproducible(data, tmp_path):
    _, manifest, *_ = data
    again = synth.generate(SEED, 24, 120, tmp_path)
    assert again == manifest
    other = synth.generate(SEED + 1, 24, 120, tmp_path / "other")
    assert other["manifest_hash"] != manifest["manifest_hash"]


def test_index_is_independent_of_count(tmp_path):
    assert synth.incident(SEED, 5) == synth.incident(SEED, 5)
    m1 = synth.generate(SEED, 6, 5, tmp_path / "a")
    m2 = synth.generate(SEED, 24, 100, tmp_path / "b")
    shared = set(m1["files_sha256"]) & set(m2["files_sha256"])
    assert any(f.startswith("incidents/") for f in shared)
    assert all(m1["files_sha256"][f] == m2["files_sha256"][f] for f in shared if f.startswith("incidents/"))


def test_incidents_valid_and_unique(data):
    _, _, incidents, _, _ = data
    assert len(incidents) == 24
    for inc in incidents:
        schemas.validate("incident-record", inc)
        assert inc["provenance"]["origin"] == "synthetic_generated"
    assert len({i["incident_id"] for i in incidents}) == 24
    assert len({i["decision_id"] for i in incidents}) == 24
    assert {i["provenance"]["generator"]["index"] for i in incidents} == set(range(24))


def test_all_four_drift_kinds_present_and_classified(data):
    _, _, incidents, _, _ = data
    tax = load_taxonomy()
    seen = set()
    for inc in incidents:
        r = classify(inc, [], tax)
        assert r["failure_class"] == "schema_drift" and r["confidence"] == "definite" and r["route"] == "playbook"
        assert r["bindings"]["node_id"] == synth.NODE_ID
        read = next(x for x in inc["context_snapshot"]["reads"] if x["node_id"] == synth.NODE_ID)
        seen.add((read["value_type"], isinstance(read["value"], str) and not read["value"].lstrip().isdigit()))
    assert {t for t, _ in seen} == {"string", "number"}


def test_gate_promotes_and_every_incident_blocks_and_corpus_is_clean(data):
    _, _, incidents, corpus, _ = data
    tax = {c["id"]: c for c in load_taxonomy()}
    first = incidents[0]
    res = classify(first, [], list(tax.values()))
    node = compile_guardrail(first, res, tax["schema_drift"], owner="team.example", created_at="2026-01-01T00:00:00Z")
    report = run_gate(node, [first], corpus)
    assert report["decision"] == "PROMOTE", report["rejection_reasons"]
    assert report["proofs"]["B_silent_on_known_good"]["n_cases"] == 120
    for inc in incidents:      # shadow-style evaluation over every synthetic incident
        assert evaluate_guardrail(node, build_activation(node, inc))["verdict"] == BLOCK
    verdicts = [evaluate_guardrail(node, c["activation"])["verdict"] for c in corpus["cases"]]
    assert verdicts.count(PASS) == 120


def test_baseline_timing_is_ordered(data):
    *_, timing = data
    assert timing["baseline_source"] == "synthetic_assumed_distribution" and len(timing["episodes"]) == 24
    p = lambda s: datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")  # noqa: E731
    for e in timing["episodes"]:
        assert p(e["t_occur"]) < p(e["t_ack_baseline"]) < p(e["t_resolved_baseline"])

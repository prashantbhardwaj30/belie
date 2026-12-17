"""Belie stale-income replay: CAPTURE -> CLASSIFY -> REMEDIATE -> FORGE -> EMBED -> before/after.

Run from the repo root:  python demo/replay.py
Deterministic, offline. All data is fictional.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "demo"))

from belie.classify import classify, load_taxonomy, to_record  # noqa: E402
from belie.forge.compile import compile_guardrail, render  # noqa: E402
from belie.forge.gate import run_gate  # noqa: E402
from belie.guardrail import guardrail_ref  # noqa: E402
from belie.schemas import validate  # noqa: E402
import sim  # noqa: E402

DEMO = ROOT / "demo" / "stale_income"
NOW = "2026-12-11T06:42:10Z"          # original decision time
LATER = "2026-12-12T12:00:00Z"        # after remediation


def say(step: str, msg: str = "") -> None:
    print(f"\n=== {step} ===" if not msg else f"  {msg}")


def main(write_generated: bool = True) -> int:
    incident = json.loads((DEMO / "incident.json").read_text(encoding="utf-8"))
    corpus = json.loads((DEMO / "known_good_corpus.json").read_text(encoding="utf-8"))

    say("1 CAPTURE")
    validate("incident-record", incident)
    r = incident["context_snapshot"]["reads"][0]
    say("", f"{incident['incident_id']} decision {incident['decision_id']} by {incident['agent_id']}@{incident['agent_version']}")
    say("", f"read {r['node_id']} = {r['value']} (record {r['source']['record_version']}, as_of {r['freshness']['as_of']}, SLA {r['freshness']['sla_hours']}h)")
    say("", f"source watermark at decision time = {r['source']['watermark_version']}  <-- fabric was behind")
    asm = incident["belief_state"]["assumptions"][0]
    say("", f"belief: '{asm['statement']}' checked={asm['checked']}")
    eva = incident["expected_vs_actual"]
    say("", f"actual={eva['actual_verdict']} expected={eva['expected_verdict']} severity={incident['severity']} detected_by={incident['outcome']['detected_by']}")
    say("", "schema: VALID (incident-record 1.0.0)")

    say("2 CLASSIFY")
    taxonomy = {c["id"]: c for c in load_taxonomy()}
    result = classify(incident, flagged_decision_ids=[])
    say("", f"failure_class={result['failure_class']} confidence={result['confidence']} secondary={result['secondary_classes']}")
    say("", f"bindings={result['bindings']} -> playbook {result['playbook']['id']}@{result['playbook']['version']} route={result['route']}")
    cls = taxonomy[result["failure_class"]]

    say("3 REMEDIATE (deterministic playbook)")
    fabric, src = sim.build_world()
    params = dict(result["bindings"])
    for step in render(cls["playbook"]["steps"], params):
        say("", f"- {step['action']} {step.get('args', {})}")
    fabric.quarantine(sim.INCOME, sim.CASE, incident["incident_id"], "stale_context")
    lv = fabric.value(sim.INCOME, sim.CASE)["last_verified"]
    say("", f"  quarantined; last verified value {lv['value']} ({lv['record_version']}) usable read-only, final actions blocked")
    sim.refresh_from_source(fabric, src, sim.INCOME, sim.CASE, LATER)
    say("", f"  refreshed: fabric now {fabric.value(sim.INCOME, sim.CASE)['value']} ({fabric.value(sim.INCOME, sim.CASE)['record_version']})")

    say("4 FORGE (three-proof gate)")
    candidate = compile_guardrail(incident, result, cls, owner="team.credit_features", created_at="2026-12-12T12:05:00Z")
    validate("guardrail-node", candidate)
    say("", f"candidate {guardrail_ref(candidate)}")
    say("", f"pass_when: {candidate['constraint']['pass_when']}")
    report = run_gate(candidate, [incident], corpus)
    validate("forge-report", report)
    p = report["proofs"]
    a = p["A_fires_on_defect"]
    say("", f"A fires on defect:        {a['status'].upper()}  verdict={a['cases'][0]['verdict']} {a['cases'][0]['reason_codes']}")
    b = p["B_silent_on_known_good"]
    say("", f"B silent on known-good:   {b['status'].upper()}  {b['n_cases']} cases ({b['n_boundary']} boundary) counts={b['counts']}")
    c = p["C_declares_cannot_evaluate"]
    say("", f"C declares can't-evaluate: {c['status'].upper()}  {c['n_ok']}/{c['n_probes']} probes -> CANNOT_EVALUATE with expected reason")
    say("", f"decision={report['decision']} report_hash={report['report_hash'][:16]}...")

    say("5 EMBED")
    node = fabric.embed_guardrail(candidate, report)
    incident_after = copy.deepcopy(incident)
    incident_after["failure_class"] = result["failure_class"]
    incident_after["classification"] = to_record(result)
    incident_after["guardrail_id"] = guardrail_ref(node)
    validate("incident-record", incident_after)
    say("", f"{guardrail_ref(node)} status={node['status']} at {fabric.version}")
    say("", f"edges: {[e for e in fabric.edges if e[0] == guardrail_ref(node)]}")
    say("", f"incident.guardrail_id -> {incident_after['guardrail_id']}")
    if write_generated:
        gen = DEMO / "generated"
        gen.mkdir(exist_ok=True)
        (gen / "guardrail-node.json").write_text(json.dumps(node, indent=2) + "\n", encoding="utf-8")
        (gen / "forge-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (gen / "incident-after.json").write_text(json.dumps(incident_after, indent=2) + "\n", encoding="utf-8")

    say("6 BEFORE / AFTER")
    w0, s0 = sim.build_world()
    before = sim.decide(w0, s0, NOW, enforce=False)
    say("", f"BEFORE (no guardrail): verdict={before['verdict']} income_used={before['income_used']} FOIR={before['foir']} (max {before['foir_max']})")
    w1, s1 = sim.build_world()
    w1.embed_guardrail(candidate, report)
    after = sim.decide(w1, s1, NOW)
    chk = after["checks"][0]
    say("", f"AFTER, same stale state: guardrail {chk['verdict']} {chk['reason_codes']} -> route={after['route']}")
    sim.refresh_from_source(w1, s1, sim.INCOME, sim.CASE, NOW)
    after2 = sim.decide(w1, s1, NOW)
    say("", f"AFTER refresh + requeue: guardrail {after2['checks'][0]['verdict']} -> verdict={after2['verdict']} income_used={after2['income_used']} FOIR={after2['foir']}")
    w2, s2 = sim.build_world()
    w2.embed_guardrail(candidate, report)
    s2.watermark_feed_up = False
    ce = sim.decide(w2, s2, NOW)
    say("", f"AFTER, watermark feed down: guardrail {ce['checks'][0]['verdict']} {ce['checks'][0]['reason_codes']} -> route={ce['route']} (never a silent PASS)")
    for v in (chk, after2["checks"][0], ce["checks"][0]):
        validate("verdict", v)
    ok = before["verdict"] == "approve" and after["verdict"] == "hold" and after2["verdict"] == "refer" and ce["verdict"] == "hold"
    print("\nRESULT:", "OK" if ok else "UNEXPECTED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

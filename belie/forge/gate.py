"""FORGE GATE: three proofs a candidate guardrail must pass before promotion.

A  fires on the original defect      -> BLOCK on every origin incident (CANNOT_EVALUATE is a fail)
B  silent on known-good cases        -> PASS on the known-good corpus within budgets (default 0/0)
C  declares when it cannot evaluate  -> every declared input is referenced honestly, and every
                                         missing/null/mistyped/stale probe returns CANNOT_EVALUATE
                                         with the expected reason code (never PASS, never BLOCK)
"""
from __future__ import annotations

import copy
import re
from datetime import timedelta

from ..guardrail import BLOCK, CANNOT_EVALUATE, PASS, content_hash, evaluate_guardrail, guardrail_ref
from ..util import del_path, fmt_ts, parse_ts, set_path, sha256_hex
from .compile import build_activation

GATE_VERSION = "1.0.0"
DEFAULTS = {"min_corpus_cases": 30, "min_boundary_cases": 3, "false_positive_budget": 0, "cannot_evaluate_budget": 0}
WRONG_TYPE = {"string": 12345, "integer": "80k", "number": "0.5x", "boolean": "yes",
              "timestamp": "31/12/2026", "string_array": "not-a-list"}
_CEL_METHODS = {"all", "exists", "exists_one", "map", "filter", "size", "contains", "startsWith", "endsWith", "matches"}
_STR = re.compile(r'"(?:\\.|[^"\\])*"' + r"|'(?:\\.|[^'\\])*'")
_PATH = re.compile(r"(?<![\w.])([a-z_][a-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)")


def undeclared_inputs(node: dict) -> list[str]:
    """Paths referenced in pass_when but absent from requires. Regex-based; see docs/forge-gate.md limits."""
    expr = _STR.sub('""', node["constraint"]["pass_when"])
    declared = {r["path"] for r in node["constraint"]["requires"]} | {"now"}
    used = set()
    for p in _PATH.findall(expr):
        parts = p.split(".")
        if parts[-1] in _CEL_METHODS:
            parts = parts[:-1]
        if len(parts) > 1:
            used.add(".".join(parts))
    return sorted(u for u in used if u not in declared)


def proof_a(node: dict, incidents: list[dict]) -> dict:
    cases, failures = [], []
    for inc in incidents:
        v = evaluate_guardrail(node, build_activation(node, inc))
        cases.append({"incident_id": inc["incident_id"], "verdict": v["verdict"], "reason_codes": v["reason_codes"]})
        if v["verdict"] != BLOCK:
            failures.append(f"{inc['incident_id']}: expected BLOCK, got {v['verdict']} {v['reason_codes']}")
    if not incidents:
        failures.append("no origin incidents supplied")
    return {"status": "fail" if failures else "pass", "failures": failures, "cases": cases}


def proof_b(node: dict, corpus: dict, origin_decision_ids: set[str], cfg: dict) -> dict:
    cases = corpus.get("cases", [])
    failures: list[str] = []
    ids = [c["case_id"] for c in cases]
    if len(set(ids)) != len(ids):
        failures.append("corpus: duplicate case_id")
    overlap = sorted({c["decision_id"] for c in cases} & origin_decision_ids)
    if overlap:
        failures.append(f"corpus: contains origin decision(s) {overlap}")
    n_boundary = sum(1 for c in cases if "boundary" in c.get("tags", []))
    if len(cases) < cfg["min_corpus_cases"]:
        failures.append(f"corpus: {len(cases)} cases < min {cfg['min_corpus_cases']}")
    if n_boundary < cfg["min_boundary_cases"]:
        failures.append(f"corpus: {n_boundary} boundary cases < min {cfg['min_boundary_cases']}")
    counts = {PASS: 0, BLOCK: 0, CANNOT_EVALUATE: 0}
    offending = []
    for c in cases:
        v = evaluate_guardrail(node, c["activation"])
        counts[v["verdict"]] += 1
        if v["verdict"] != PASS:
            offending.append(c["case_id"])
    if counts[BLOCK] > cfg["false_positive_budget"]:
        failures.append(f"false positives: {counts[BLOCK]} BLOCK > budget {cfg['false_positive_budget']}")
    if counts[CANNOT_EVALUATE] > cfg["cannot_evaluate_budget"]:
        failures.append(f"known-good CANNOT_EVALUATE: {counts[CANNOT_EVALUATE]} > budget {cfg['cannot_evaluate_budget']}")
    return {
        "status": "fail" if failures else "pass", "failures": failures,
        "corpus_id": corpus.get("corpus_id"), "corpus_hash": sha256_hex(cases),
        "n_cases": len(cases), "n_boundary": n_boundary, "counts": counts, "offending_case_ids": offending[:10],
    }


def _probes(node: dict, base: dict, label: str) -> list[tuple[str, dict, str]]:
    out = []
    def mk(pid: str, fn, expected: str) -> None:
        a = copy.deepcopy(base)
        fn(a)
        out.append((f"{label}:{pid}", a, expected))
    mk("now:missing", lambda a: del_path(a, "now"), "MISSING_INPUT")
    now = parse_ts(base.get("now"))
    for req in node["constraint"]["requires"]:
        p, t = req["path"], req["type"]
        mk(f"{p}:missing", lambda a, p=p: del_path(a, p), "MISSING_INPUT")
        mk(f"{p}:null", lambda a, p=p: set_path(a, p, None), "NULL_INPUT")
        mk(f"{p}:wrong_type", lambda a, p=p, t=t: set_path(a, p, WRONG_TYPE[t]), "TYPE_MISMATCH")
        if req.get("max_age_hours") is not None and now is not None:
            old = fmt_ts(now - timedelta(hours=req["max_age_hours"] + 1))
            mk(f"{p}:stale", lambda a, p=p, old=old: set_path(a, p, old), "STALE_INPUT")
    return out


def proof_c(node: dict, bases: list[tuple[str, dict]]) -> dict:
    failures: list[str] = []
    undeclared = undeclared_inputs(node)
    if undeclared:
        failures.append(f"pass_when references undeclared inputs {undeclared}")
    results = []
    for label, base in bases:
        for pid, act, expected in _probes(node, base, label):
            v = evaluate_guardrail(node, act)
            ok = v["verdict"] == CANNOT_EVALUATE and expected in v["reason_codes"]
            results.append({"probe_id": pid, "expected": expected, "verdict": v["verdict"],
                            "reason_codes": v["reason_codes"], "ok": ok})
            if not ok:
                failures.append(f"{pid}: expected CANNOT_EVALUATE/{expected}, got {v['verdict']} {v['reason_codes']}")
    return {"status": "fail" if failures else "pass", "failures": failures, "undeclared_inputs": undeclared,
            "n_probes": len(results), "n_ok": sum(r["ok"] for r in results), "probes": results}


def run_gate(node: dict, incidents: list[dict], corpus: dict, config: dict | None = None) -> dict:
    cfg = {**DEFAULTS, **(config or {})}
    a = proof_a(node, incidents)
    b = proof_b(node, corpus, {i["decision_id"] for i in incidents}, cfg)
    bases = [(i["incident_id"], build_activation(node, i)) for i in incidents]
    if corpus.get("cases"):
        bases.append((corpus["cases"][0]["case_id"], corpus["cases"][0]["activation"]))
    c = proof_c(node, bases)
    proofs = {"A_fires_on_defect": a, "B_silent_on_known_good": b, "C_declares_cannot_evaluate": c}
    reasons = [f"{name}: {msg}" for name, p in proofs.items() for msg in p["failures"]]
    report = {
        "report_version": "1.0.0", "gate_version": GATE_VERSION,
        "guardrail_id": guardrail_ref(node), "guardrail_hash": content_hash(node),
        "config": cfg, "proofs": proofs,
        "decision": "REJECT" if reasons else "PROMOTE", "rejection_reasons": reasons,
    }
    report["report_hash"] = sha256_hex(report)
    return report

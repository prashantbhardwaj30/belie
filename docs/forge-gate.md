# Forge gate (FORGE)

Reference: `belie/forge/gate.py`, report schema `schemas/forge-report.schema.json`, verdict schema `schemas/verdict.schema.json`.

A candidate guardrail (compiled from the class's `guardrail_template` with the classifier's bindings) is promoted only if all three proofs pass. The gate is deterministic: same candidate + incidents + corpus -> same report hash.

## Verdict contract (tri-state)

```json
{"guardrail_id": "gr:stale_context/feat:applicant.monthly_income@1.0.0",
 "verdict": "CANNOT_EVALUATE",
 "reason_codes": ["NULL_INPUT"],
 "input_problems": [{"path": "source.watermark_version", "problem": "NULL_INPUT"},
                    {"path": "source.watermark_at", "problem": "NULL_INPUT"}],
 "detail": null,
 "route": "fallback_verified_readonly_then_refer",
 "input_hash": "<sha256 of canonical activation>"}
```

Evaluation order (belie/guardrail.py):
1. `now` must exist and parse; every `constraint.requires[]` path must be present (`MISSING_INPUT`), non-null (`NULL_INPUT`), of the declared type (`TYPE_MISMATCH`), and, if `max_age_hours` is set, no older than that (`STALE_INPUT`). Any problem -> `CANNOT_EVALUATE`; the CEL expression is not run.
2. CEL raises -> `CANNOT_EVALUATE / EVAL_ERROR`. Result not a bool -> `NON_BOOLEAN_RESULT`.
3. `true` -> PASS (route `proceed`); `false` -> BLOCK (`CONSTRAINT_FALSE`). Routes for BLOCK and CANNOT_EVALUATE come from the node's `on_verdict`.

The schema enforces: PASS has no reason codes and route `proceed`; CANNOT_EVALUATE has at least one reason code. Why the pre-check matters: CEL's `||` absorbs errors (`true || error == true`), so relying on CEL errors alone could turn a missing field into a PASS.

## Proof A — fires on the original defect

- Input: every incident in `lineage.origin_incident_ids` (one for v1; all of them on supersede). Activation is rebuilt from the incident via `replay.select` + `replay.input_map`, with `now = incident.timestamp`.
- Pass: verdict is BLOCK for every origin incident.
- Fail: PASS (guardrail does not catch the defect) or CANNOT_EVALUATE (guardrail cannot even see the defect; the incident lacks the inputs the guardrail needs -> fix capture first).

## Proof B — silent on known-good cases

Corpus requirements (enforced in code unless marked *policy*):
- ≥ `min_corpus_cases` (default 30) cases; ≥ `min_boundary_cases` (default 3) tagged `boundary` (e.g., age 719h vs SLA 720h; watermark 23h old vs 24h limit).
- Unique `case_id`; no case may share a `decision_id` with an origin incident.
- *Policy*: cases come from ledger decisions in the same `applies_to` scope with confirmed-good outcomes (reviewer confirmed, or N days without dispute/reversal), mapped through the same `input_map`; cover product, channel and region mix; versioned and hashed (`corpus_hash` in the report).
- Pass: BLOCK count ≤ `false_positive_budget` (default **0**) and CANNOT_EVALUATE count ≤ `cannot_evaluate_budget` (default **0**; a guardrail that cannot evaluate good traffic just moves load to humans).
- Raising either budget above 0 is a reviewed config change recorded in the report.
- Limit: 30 cases with 0 false positives supports roughly "FP rate < 10% at 95% confidence" (rule of three: 3/n). For stronger claims, use a larger corpus or shadow mode before activation. Corpus quality, not size, is the main risk.

## Proof C — declares when it cannot evaluate

1. **Declared-input lint**: every dotted path used in `pass_when` must be in `requires` (plus `now`). Undeclared input -> fail (it would bypass the pre-check).
2. **Mutation probes**, generated from each origin-incident activation and the first corpus case: for every required path — delete it (expect `MISSING_INPUT`), set null (`NULL_INPUT`), set a wrong-typed value (`TYPE_MISMATCH`), and if `max_age_hours` is set, age it past the limit (`STALE_INPUT`); also delete `now`.
- Pass: every probe returns CANNOT_EVALUATE with the expected reason. Any PASS or BLOCK on a probe fails proof C.
- Stale-income demo: 28/28 probes.

## Promotion vs rejection

```json
{"report_version": "1.0.0", "gate_version": "1.0.0",
 "guardrail_id": "gr:stale_context/feat:applicant.monthly_income@1.0.0",
 "guardrail_hash": "<sha256 of content excluding status/superseded_by/forge_report_hash>",
 "config": {"min_corpus_cases": 30, "min_boundary_cases": 3, "false_positive_budget": 0, "cannot_evaluate_budget": 0},
 "proofs": {"A_fires_on_defect": {"status": "pass", "failures": [], "...": "..."},
            "B_silent_on_known_good": {"status": "pass", "failures": [], "counts": {"PASS": 40, "BLOCK": 0, "CANNOT_EVALUATE": 0}},
            "C_declares_cannot_evaluate": {"status": "pass", "failures": [], "n_probes": 28, "n_ok": 28}},
 "decision": "PROMOTE", "rejection_reasons": [], "report_hash": "<sha256>"}
```

- PROMOTE: EMBED may install the node; the fabric checks that `report.guardrail_hash` matches the candidate, so a guardrail edited after the gate cannot be embedded.
- REJECT: `rejection_reasons` lists each failed check; the candidate gets status `rejected` and the incident goes to HITL. Typical fixes: capture more fields (A), narrow `applies_to` or loosen the bound (B), declare inputs (C).

## Limits

- The lint is regex-based: it strips string literals and CEL method suffixes (`.all/.exists/.size` ...). A future version should walk the celpy AST instead.
- Probes cover input defects only, not semantic errors in the expression. Proofs A and B cover the semantics, and only as far as the corpus does.
- The gate proves behaviour on the evidence it gets. It does not prove the guardrail is the right policy; a credit-policy owner still approves guardrails that change approval rates (*policy*).

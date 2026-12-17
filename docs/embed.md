# Embed (EMBED): guardrails as Context Fabric nodes

Schema: `schemas/guardrail-node.schema.json`. Reference: `belie/fabric.py`.

## Node (as embedded by the demo)

```json
{"node_id": "gr:stale_context/feat:applicant.monthly_income", "node_type": "guardrail",
 "version": "1.0.0", "status": "active", "owner": "team.credit_features", "created_at": "2026-12-12T12:05:00Z",
 "guardrail_kind": "policy_rule",
 "applies_to": {"action_types": ["loan.approve"], "node_ids": ["feat:applicant.monthly_income"], "tool_ids": []},
 "constraint": {"language": "cel",
   "requires": [{"path": "node.source_record_version", "type": "string", "max_age_hours": null},
                {"path": "node.as_of", "type": "timestamp", "max_age_hours": null},
                {"path": "source.watermark_version", "type": "string", "max_age_hours": null},
                {"path": "source.watermark_at", "type": "timestamp", "max_age_hours": 24}],
   "pass_when": "node.source_record_version == source.watermark_version && timestamp(now) - timestamp(node.as_of) <= duration(\"720h\")"},
 "on_verdict": {"BLOCK": "refresh_and_requeue", "CANNOT_EVALUATE": "fallback_verified_readonly_then_refer"},
 "replay": {"select": {"read_node_id": "feat:applicant.monthly_income"},
            "input_map": {"now": "incident.timestamp", "node.as_of": "read.freshness.as_of", "...": "..."}},
 "lineage": {"incident_id": "INC-20261212-0417", "decision_id": "DEC-20261211-0000917",
             "failure_class": "stale_context", "playbook_id": "pb.stale_context", "playbook_version": "1.0.0",
             "forge_report_hash": "<sha256>", "origin_incident_ids": ["INC-20261212-0417"], "supersedes": null},
 "superseded_by": null}
```

Graph edges written on embed: `(guardrail@ver) -CONSTRAINS-> (data node)` for each `applies_to.node_ids`, and `(guardrail@ver) -DERIVED_FROM-> (incident)`. The incident's `guardrail_id` is set to `gr:<class>/<target>@<semver>`.

The guardrail sits in the same graph as the features, mappings and policy params it constrains. A query for `feat:applicant.monthly_income` can return its constraints and the incidents behind them. This is the "integrated into the truth layer" claim. Mechanically it is a graph edge plus a lookup in the pre-action hook.

## Constraint expression language: CEL (chosen)

| | CEL | JSON-Logic | Rego (OPA) |
|---|---|---|---|
| Python | `cel-python` (pure Python, PyPI 0.5.0, Cloud Custodian project) | several small libs (e.g. json-logic-py); maintenance uneven — verify before use | OPA as a sidecar/binary or via WASM; native Python options exist (e.g. regorus bindings) — **not verified here** |
| Guarantees | Not Turing-complete, side-effect free, typed. Used in Kubernetes ValidatingAdmissionPolicy and Google Cloud IAM Conditions | Not Turing-complete, untyped, verbose JSON trees | Datalog-style, very expressive; built for policy decisions over JSON |
| Fit for Belie | Readable one-line constraints, timestamps/durations built in, easy to template, typed errors | Easy to generate, hard to review | Best for large policy bundles and partial evaluation; heavier runtime and learning curve |
| Tradeoff | cel-python is pre-1.0 and slower than cel-go; `||`/`&&` absorb errors (handled by the requires pre-check) | weak typing makes CANNOT_EVALUATE semantics harder | adds a second language and runtime to a Python stack |

Choice: CEL for v1 because it is typed, cannot loop or cause side effects, is readable in code review, and runs in-process in Python. If guardrails later become organisation-wide policy bundles with many rules per decision, revisit OPA/Rego. The node format keeps `constraint.language`, so a second language can be added without a schema break.

## Lineage pointer

`lineage = {incident_id, decision_id, failure_class, playbook_id, playbook_version, forge_report_hash, origin_incident_ids[], supersedes}`
- `forge_report_hash` must be set for active, superseded and retired nodes (schema if/then). The fabric refuses to embed if the report's `guardrail_hash` does not match the node content.
- `origin_incident_ids` accumulates across versions, and every new version must re-pass proof A on all of them. A guardrail that stops firing on an old incident cannot supersede.
- Not original: this is a minimal provenance record. If you already emit OpenLineage, carry these fields as a custom facet rather than inventing a parallel store.

## Versioning rule

- `(node_id, version)` is immutable. Only `status` and `superseded_by` change, through fabric lifecycle events.
- Change = new version + full gate re-run + `lineage.supersedes` pointing at the active version. The old version becomes `superseded`; one active version per node_id.
- Semver: **MAJOR** = input contract (`requires` paths/types) or `applies_to` scope changes; **MINOR** = `pass_when` or `on_verdict` change with the same contract; **PATCH** = owner/metadata only (still re-gated; it is cheap).
- Pinning: a decision records `fabric_version` and the guardrail refs it evaluated (`pre_action_checks`). Batch jobs may pin data node versions, but **final actions always resolve guardrails at the current fabric head**, so pinning cannot skip a newer guardrail.
- Data-node side of EMBED (schema drift): the mapping node gets `compatibility: {status: warning, pinned_version, incident_id}`. Agents reading it get the pinned contract until reconciliation publishes a new mapping version.

## How an agent retrieves guardrails before acting

1. The agent plans an action (`loan.approve`) and the fabric nodes and tools it will use.
2. The **runtime pre-action hook** (tool middleware, not the LLM) calls `fabric.guardrails_for(action_type, node_ids, tool_ids)`, builds each guardrail's activation with the same shape as `replay.input_map`, and evaluates it.
3. Any non-PASS stops the action and follows `on_verdict`. Verdicts are written to `action_taken.pre_action_checks`.
4. The LLM may receive a short list of applicable guardrails in context to plan better. Enforcement never depends on it reading that list.

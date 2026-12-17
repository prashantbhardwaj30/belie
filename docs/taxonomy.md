# Failure taxonomy (CLASSIFY)

Each class is one YAML file in `taxonomy/`: `trigger.cel` (CEL over the incident record, plus `ledger.flagged_decision_ids`), `trigger.bind` (values the playbook/guardrail template need), `playbook.steps` and `playbook.guardrail_template`. Triggers are deterministic; no LLM.

| # | Class | Detection signal (trace must contain) | Trigger (summary of CEL) | Default remediation | Credit example (fictional values) |
|---|---|---|---|---|---|
| 10 | cascade | lineage.upstream_decision_ids; reads with node_type agent_output + produced_by_decision_id; ledger flagged set | an upstream decision is flagged AND an agent_output read came from a flagged decision | link parent incident, requeue all decisions that consumed that upstream decision, classify upstream separately; guardrail: premise must be "clean" | Extraction agent reads salary credit 1,80,000 for 80,000; underwriting agent uses it |
| 20 | schema_drift | belief_state.declared_types; reads[].value_type (writer-observed); reads[].node_version | declared type != observed type (integer counts as number) | quarantine mapping node globally, route to human, pin mapping version with compatibility warning, open reconciliation; guardrail: type check | BureauMapper's bureau score mapping says integer, upstream sends "750-A" |
| 30 | stale_context | reads[].source.record_version, watermark_version, freshness.as_of, sla_hours, read_at | watermark_version present and != record_version, OR read_at - as_of > SLA | quarantine entity value, last-verified read-only mode, refresh from source, requeue affected decisions; guardrail: version sync + SLA | Income 80,000 (r3) used; source had 60,000 (r4) for 21 days; age within SLA |
| 40 | overprivileged_call | tool_calls[].scopes_used, scopes_required (from fabric tool policy) | any used scope not in required scopes | revoke excess scope, notify owner, hold same-tool decisions since deploy; guardrail: allow-list of scopes | Hard-enquiry scope used for a soft pre-qualification pull (scope names fictional) |
| 50 | threshold_violation | belief_state.thresholds; read of the threshold's node; action verdict | limit_believed != fabric limit, OR approve while observed value breaches limit | hold affected approvals, route to policy review, fix agent to read limit from fabric; guardrail: compare against fabric limit | Policy FOIR max 0.50, agent prompt still 0.55, approves at 0.53 |

## Precedence and tie-break

1. All five triggers are evaluated. Matches are ordered by `precedence` (lower first). The first match is `failure_class`; the rest go to `classification.secondary_classes`.
2. Order rationale: **cascade** first (root cause is elsewhere; fixing this decision alone hides it) -> **schema_drift** (when types are wrong, freshness/threshold comparisons are meaningless) -> **stale_context** -> **overprivileged_call** -> **threshold_violation** (most often a symptom of one of the above).
3. `always_remediate: true` (overprivileged_call) runs its own playbook even as a secondary class: a permission defect is independent of the data defect.
4. A trigger that errors (e.g., CEL cannot compare "750-A" with 700) is recorded in `rule_errors` and treated as not matched. If an erroring rule has **higher** precedence than the winning match, `confidence = provisional` and the route is `hitl_confirm` (a human confirms before the playbook runs).

## UNCLASSIFIED -> HITL

No match -> `failure_class = unclassified`, route `hitl_triage`. The reviewer must end with one of:
- **Existing class, rule gap**: fix the trigger, add the incident as a test fixture that must now match.
- **New class**: new YAML (unique precedence, trigger, bindings, playbook, guardrail template) + fixture incident + test that it compiles and passes proof A on its fixture. Reviewed like code.
- **Not a defect**: close with reason; the record stays in the ledger.

Until then no guardrail is forged from that incident.

## Playbook action vocabulary (deterministic executors)

`quarantine_node, set_read_mode, refresh_from_source, requeue_decisions, hold_decisions, route_to_human, pin_version, open_schema_reconciliation, revoke_scope, notify_owner, link_parent_incident, classify_upstream, register_known_pattern, forge_guardrail`. Each executor is ordinary code with its own tests; the YAML only orders and parameterises them.

**Change from the original stale-income playbook:** "fall back to cached verified value" would reproduce the 80,000 error, because the last *verified* value was the stale one. In this spec the fallback is **read-only**: usable for pre-fill or estimates, never for approve/sanction until the refresh lands.

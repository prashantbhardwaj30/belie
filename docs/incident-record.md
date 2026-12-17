# Incident record (CAPTURE)

Schema: `schemas/incident-record.schema.json` (draft 2020-12, `additionalProperties: false` everywhere).

Write rules
- Append-only. After write, only `failure_class`, `classification` (by CLASSIFY) and `guardrail_id` (by EMBED) may change, and only from null. `provenance` is required, set once at write time, and never changes. Storage should hash-chain records (ledger concern, not a record field).
- `value_type` is computed by the ledger writer from the raw value, never reported by the agent.
- Timestamps are UTC `YYYY-MM-DDTHH:MM:SSZ` only; no offsets, no fractions (removes tz ambiguity in replay).
- Every decision writes a *decision trace* with the same shape minus outcome, expected_vs_actual, severity, failure_class, classification, guardrail_id. A trace becomes an incident when flagged. (Design choice: putting every decision in the incident schema would force fake severities.)
- Numbers compared in thresholds must use the same JSON number kind as the fabric limit (CEL does not compare int with double; the rule then errors and is logged, not matched).

## Field rationale

| Field | Why it earns its place (credit decisioning) |
|---|---|
| schema_version | Replays must know which contract a 2-year-old record used. |
| incident_id | Key for guardrail lineage (`origin_incident_ids`). |
| timestamp | Decision time; guardrail replay evaluates "as of" this instant (proof A). |
| agent_id, agent_version | Regressions are per agent version; overprivilege blast radius is "since deploy". |
| decision_id | Join key for cascade lineage and for excluding origin decisions from the known-good corpus. |
| case_ref | Pseudonymous; lets ops re-open the case without PII in the ledger. |
| context_snapshot.fabric_version | Reproduces exactly which fabric state (incl. guardrails) was visible. |
| reads[].node_id / node_type / node_version | What was read and under which contract version (mapping pin). |
| reads[].entity_ref | Distinguishes applicant-level values from global policy params. |
| reads[].value + value_type | Raw value and observed type: the schema-drift signal. |
| reads[].read_at, freshness.as_of, sla_hours | SLA arm of stale_context. |
| reads[].source.record_version / watermark_version / watermark_at | Version arm of stale_context: catches stale data inside the SLA. |
| reads[].node_status_at_read | Reading a quarantined node is its own defect. |
| reads[].produced_by_decision_id | Cascade lineage at premise level. |
| belief_state.declared_types | What the agent assumed; compared with value_type. |
| belief_state.thresholds | Limit the agent applied vs the fabric's limit; observed value as the agent held it. |
| belief_state.assumptions[].checked | Separates "verified" from "assumed" — the belief-state core. |
| action_taken.action_type / verdict / amount_inr | Guardrail scoping and exposure sizing. |
| action_taken.tool_calls[].scopes_used / scopes_required | Overprivileged-call signal. |
| action_taken.pre_action_checks | Which guardrails ran and their verdicts; a PASS here plus an incident = guardrail defect -> supersede. |
| outcome.status / error_code | loud_crash vs silent_wrong evidence. |
| outcome.detected_by / detected_at | Detection latency (MTTD) and channel mix. |
| expected_vs_actual | The delta that makes it an incident; basis records how "expected" was established. |
| severity | silent_wrong / loud_crash / near_miss triage. |
| failure_class / classification | Classifier output + audit (version, secondary classes, rule errors, confidence). |
| guardrail_id | `gr:<class>/<target>@<semver>` — traceability incident -> guardrail. |
| lineage.upstream_decision_ids / parent_incident_id / trace_id | Cascade, root-cause link, and pointer to raw OTel trace (tool I/O is not duplicated here). |
| provenance.origin / protocol_version / generator / public_source | Clean-room control: every record says whether it is synthetic_generated (reproducible from script, seed, index), synthetic_handwritten, or public_source_anonymized (public URL, retrieval date, terms, adaptation note). No other origin validates. See clean-room-protocol.md. |

Deliberately excluded: prompts, full model I/O, chain-of-thought (kept in the trace store via trace_id), PII, model temperature (belongs to agent_version config).

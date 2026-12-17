# Demo script — stale income (~2:00)

Run: `python demo/replay.py` (offline, deterministic). Read along with the console output; all data is fictional.

| Time | Screen | Narration |
|---|---|---|
| 0:00–0:15 | Section 1 CAPTURE | "The DecisionAgent approved a ₹6 lakh personal loan. It read monthly income 80,000 from the context fabric, record r3. The source system had already published r4 three weeks earlier. Nothing crashed. This is a silent-wrong failure, found by a human reviewer." |
| 0:15–0:30 | belief line | "The ledger stores what the agent believed: that the income was current. It marked that as assumed, not checked. And the data was only 27 days old, inside the 30-day SLA. A plain freshness timer would have let it through." |
| 0:30–0:45 | Section 2 CLASSIFY | "No LLM judge here. Five CEL rules run over the record. Stale-context matches on the version watermark, so the result is definite and the stale-context playbook runs." |
| 0:45–1:00 | Section 3 REMEDIATE | "Deterministic steps. Quarantine this applicant's income node. The last verified value stays read-only, so it can't approve anything. Refresh from source gives 60,000. Every decision that read the stale record is requeued." |
| 1:00–1:25 | Section 4 FORGE | "The playbook compiles a guardrail, and it must pass three proofs. A: on the original incident it blocks. B: across 40 known-good decisions, including boundary cases, it never blocks. C: in 28 broken-input probes it returns 'cannot evaluate', never a silent pass. All three pass, so the guardrail is promoted." |
| 1:25–1:40 | Section 5 EMBED | "The guardrail becomes a node in the same fabric, version 1.0.0. It constrains the income feature and is linked to the incident and the forge report hash. The incident now points to the guardrail ID." |
| 1:40–2:00 | Section 6 BEFORE/AFTER | "Same stale state, replayed. Before: approve at FOIR 46%. After: the pre-action hook blocks and routes to refresh. After refresh, income is 60,000, FOIR is 62%, and the case goes to an underwriter. If the watermark feed is down, the guardrail says it cannot evaluate and refers. It doesn't guess." |

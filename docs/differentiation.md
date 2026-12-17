# Differentiation and prior art

Checked by web search on 15 Dec 2026 (IST). Links are to primary pages unless noted. Belie has **no empirical results yet**. Everything below compares design, not measured effectiveness.

## Verified prior art (and corrections to the brief)

| Item | What it is (verified) | Correction / uncertainty |
|---|---|---|
| **MurphyGuard** | Nandan Singh, "MurphyGuard: A Failure-First Framework for AI Agent Guardrails", SSRN 6262758 (doi:10.2139/ssrn.6262758), about 31 pages. Built around Murphy's Law: enumerate likely failure modes, layered defenses, agent chaos engineering, continuous adversarial validation, guardrail taxonomy, pre-deployment checklist, effectiveness metrics. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6262758 | The SSRN page fetch timed out twice. This description comes from the search index summary, not the paper. "Doesn't learn from real incidents" is **not confirmed**: "continuous adversarial validation" may include post-deployment feedback. Read the paper before citing this. |
| **EVOLVE** | Yang, Liu, Liang, Ying, Wang, Wang, Liu, Tao (Beihang, NTU, Zhongguancun Lab), "Cumulative and Audited Guardrail Tool Evolution for LLM Agent Safety", arXiv:2611.02516. Tool-level self-evolving defense: security knowledge becomes executable guardrail tools that are "continuously inherited, independently audited, and iteratively refined". Reports +22% average F1 across benchmarks and backbones, plus robotic/embodied validation. https://arxiv.org/abs/2611.02516 | **Date correction: v1 is 2 Nov 2026, not Nov 2025.** Security focus is confirmed ("formulates agent security as a process of cumulative security evolution"). EVOLVE has an **audit step**, so "Belie has a gate, others don't" is too strong against EVOLVE. Its audit mechanism was not reviewed in detail, so compare it before claiming the three-proof gate is unique. |
| **AgentGuard** (the right one) | Wuyang Dai and Song Wang, "AgentGuard: Learning Execution Guardrails from Anomalous Coding-Agent Trajectories", arXiv:2609.16287 (14 Sep 2026). Learns conditional, instruction-level constraints from 642 real failure traces (461 for learning, disjoint 100-task eval), packages them as a "guardrail skill". Abnormal Execution Rate 69.0% to 26.7% with Claude Code + Haiku 4.5. https://arxiv.org/abs/2609.16287 | **Correction: framed as execution reliability, not security** (unrelated file edits, rewritten tests, ignored failed validations). That is closer to Belie's operational framing than the brief says. The guardrails are guidance activated per instruction, not hard runtime checks (based on the abstract). |
| AgentGuard (different paper) | Roham Koohestani (JetBrains Research), "AgentGuard: Runtime Verification of AI Agents", arXiv:2509.23864 (Sep 2025). Online MDP learning plus probabilistic model checking. https://www.alphaxiv.org/abs/2509.23864 | Same name, different idea. Name the arXiv ID in any comparison. |
| **Reflexion** | Shinn, Cassano, Berman, Gopinath, Narasimhan, Yao, "Reflexion: Language Agents with Verbal Reinforcement Learning", arXiv:2303.11366 (NeurIPS 2023). Verbal self-reflection stored in an episodic memory buffer. 91% pass@1 on HumanEval. https://arxiv.org/abs/2303.11366 | Characterisation confirmed: reflections are text in memory, not hard checks. |
| **Slalom blog** | Bronson Shafer, "AI agent guardrails: How to improve reliability in production", 20 Aug 2026. Three layers: runtime hooks that block, encoded skills, gate scripts that verify completion. "Start small by guarding a high-risk agent action, then add enforcement as [you] uncover new failure modes." https://www.slalom.com/us/en/blog/data-ai/ai-agent-guardrails-how-to-improve-reliability-in-production | **Correction:** the exact quote "each incident became a guardrail" was not found on the page. It **is** a named practitioner framework (three layers), so "no framework" is inaccurate. What it lacks: an incident schema, classifier, promotion gate, or lineage. Reliability-focused, based on Snowflake Cortex Code. |
| **Orbyt Labs** | "Harness Engineering", Justin Bartak, updated 2 Dec 2026: "When an agent fails, the fix becomes a check." Public, dated Failure Corpus (JSON/CSV). Each record has a countermeasure path (a test file) and states "where that check stops". https://www.orbytlabs.ai/research/harness-engineering, https://www.orbytlabs.ai/orbyt-collective/failures/75 | Characterisation confirmed, with one addition: Orbyt documents each check's limits, which overlaps with proof C. It attributes the term "harness engineering" to Mitchell Hashimoto (Feb 2026), which has not been checked. There is no semantic graph and no promotion gate. |

## Matrix

| | Failure captured | Learning source | Guardrail type | Domain | Loop closure | Evaluation rigor |
|---|---|---|---|---|---|---|
| **Belie** | Post-deployment, per production incident | Real incidents (belief state + context snapshot) | Reactive; hard executable CEL check, tri-state verdict | Credit / BFSI operations | **Integrated:** a versioned guardrail node in the Context Fabric that agents query, with edges to the data node and incident | Per-guardrail three-proof gate (fires / silent / declares cannot-evaluate); no aggregate results yet |
| MurphyGuard | Pre-deployment enumeration (plus continuous adversarial validation, not confirmed) | Enumerated / synthetic failure modes, chaos tests | Proactive, layered defenses | Horizontal (general agents) | Not a loop by design (as summarised) | Checklist and effectiveness metrics; no per-guardrail gate found |
| EVOLVE (arXiv 2611.02516) | During ongoing interaction | Risks encountered in benchmarks and embodied environments | Reactive and cumulative; executable guardrail tools | Agent security / safety, horizontal | Sidecar tool library, inherited across agents | Independent audit of tools plus benchmark F1; audit details not reviewed |
| AgentGuard (arXiv 2609.16287) | Offline, from collected failure trajectories | Real coding-agent traces | Reactive; instruction-level constraints as a skill (soft) | Coding agents, execution reliability | Sidecar skill file | Aggregate eval on disjoint tasks; no per-rule gate |
| Reflexion | Within task retries | Task feedback signals | No guardrail; verbal reflection | General reasoning and coding | Episodic memory buffer | Benchmark scores |
| Slalom (blog) | Post-hoc, as failure modes appear | Real production use | Hooks (hard), skills (soft), gate scripts | Data engineering on Snowflake | Sidecar hooks and scripts | None formal |
| Orbyt Labs | Post-incident | Real incidents in their own codebase | Check, test or gate per failure | Agent-operated codebase | Tests in repo plus public corpus | Per-countermeasure test; documents where each check stops |

**Belie's defensible claims:** the guardrail lives in the same graph as the business truth it constrains; the incident record captures belief state (assumed vs checked); every guardrail must pass a mandatory tri-state contract with declared inputs; and the taxonomy is credit-specific.

**Claims to soften:**
- "Only Belie audits guardrails" is wrong against EVOLVE.
- "Others are security-only" is wrong against AgentGuard (2609.16287), Slalom and Orbyt.

## Prior art we reuse (not original)

| Belie piece | Existing work that already does it, or close | Stance |
|---|---|---|
| Constraint language | CEL (cel-spec), used in Kubernetes ValidatingAdmissionPolicy and GCP IAM Conditions. OPA/Rego for policy-as-code | Reused as is |
| Schema-drift detection | dbt model contracts (enforced column types), Great Expectations expectations, Soda checks | Use these at the pipeline boundary to emit incidents. Belie adds only the agent-side belief comparison |
| Freshness | Soda freshness checks, feature-store TTLs (e.g. Feast feature views) | Reuse them for the SLA arm. The demo shows why the version watermark arm is still needed (a stale record inside the SLA) |
| Lineage | OpenLineage (run/job/dataset facets), W3C Trace Context / OpenTelemetry (incl. GenAI semantic conventions) | Emit Belie lineage as an OpenLineage custom facet; trace_id is a plain W3C trace id |
| Output validators with on-fail actions | Guardrails AI validators (on-fail: reask, fix, exception…), NVIDIA NeMo Guardrails (Colang rails) | Similar to on_verdict routing. Not derived from incidents and not stored in a truth graph |
| Incident -> regression test | Standard SRE practice ("every bug gets a test"); repos surfaced by search: devsoniclk/crucible, theramkm/traceval, sdamache/evalforge, hamidettefagh/incident-to-eval | **Not reviewed.** They likely overlap with CAPTURE to proof A. Check them before claiming novelty there |
| Proof B (silent on known-good) | Backtesting and champion/challenger practice in credit risk; shadow mode | Same idea, formalised as a gate with a zero false-positive default |
| Proof C probes | Mutation and property-based testing (e.g. Hypothesis) | Same technique; can be replaced by Hypothesis strategies |

**Open uncertainty:** No project was found that stores incident-derived guardrails as versioned nodes in a business-semantic graph with lineage back to the incident. That is absence of evidence from a limited search, not proof that none exists.

## Closest work to belief-state diffing (added 15 Dec 2026, IST)

Read from the arXiv abstract pages on 15 Dec 2026 only; the papers were not read in full.

| Item | What it is (from the abstract) | Relation |
|---|---|---|
| CodeTracer | Han Li et al., "CodeTracer: Towards Traceable Agent States", arXiv:2604.11641 (v3, 15 Apr 2026). Parses run artifacts of coding agents, reconstructs the state-transition history as a trace tree, and localises failure onset and its downstream chain. Uses a benchmark, CodeTraceBench. | Overlaps with tracing agent state and locating where a failure starts. The abstract does not mention diffing a declared belief against a versioned data store. |
| BeliefShift | Myakala, Agrawal, Manche, "BeliefShift: Benchmarking Temporal Belief Consistency and Opinion Drift in LLM Agents", arXiv:2603.23848 (v1, 25 Mar 2026). Benchmark of belief consistency, contradiction detection and evidence-driven revision in multi-session conversational agents. | Different problem (opinions and user preferences over time). Shares the word "belief" only. |

Stance: belief-state diffing is **not established as novel**. The search was limited, and absence of a match is not proof of absence.


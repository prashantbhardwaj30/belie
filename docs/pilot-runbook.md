# Belie pilot runbook: 4-week shadow-mode pilot (schema drift)

Version 1.0-draft, 15 Dec 2026 (IST). Status: **not yet frozen**. Section 6 and the freeze manifest become binding only when the pre-registration tag in section 7 (Week 0) is created.

All numbers marked ASSUMPTION are placeholders to be confirmed by the operating organisation. Belie has no empirical results yet (docs/differentiation.md). This pilot is designed to produce the first ones, and to be able to fail.

## 1. Purpose and limits of the evidence

The pilot tests one narrow claim: for one agent and one failure class, a deterministic Belie pipeline (CLASSIFY, FORGE gate, guardrail evaluation) detects bureau-attribute type drift much faster than the existing process, does not flag good decisions, and does so without any write path.

What the pilot cannot show, stated up front:

- **MTTA is largely detection latency by construction.** A pre-action check that fires at decision time will beat a human ticket process by hours. This shows automation of detection, not better judgement.
- **MTTR cannot be measured directly in shadow mode.** Shadow mode forbids executing the playbook, so no incident is actually resolved by Belie. M2 below is a labelled proxy.
- **Synthetic data validates mechanics only.** If the replay set is synthetic (the default in this repo), M1 and M3 describe the software on invented inputs. They are not evidence about any real organisation or real bureau feed.
- **Small samples.** 20 episodes and 100 known-good decisions give wide intervals (section 6.6).

## 2. Scope

| Item | Value |
|---|---|
| Agent | One: **DecisionAgent** (the underwriting-style agent in demo/sim.py; in a real pilot, one agent chosen by the operating organisation). |
| Failure class | One: `schema_drift` (taxonomy/schema_drift.yaml, precedence 20). Other classes are evaluated by the classifier but are not pilot endpoints. |
| Playbook | One: `pb.schema_drift` v1.0.0: quarantine_node, route_to_human, pin_version, open_schema_reconciliation, register_known_pattern, forge_guardrail. In shadow mode these steps are **proposed and logged, never executed** (section 4). |
| Scenario | A bureau attribute mapping owned by **BureauMapper** (the generic service that maps raw bureau fields to canonical attributes; node type `bureau_attribute_mapping`) is **retyped**: declared `integer`, arrives as string with suffix, numeric string, decimal, or padded string. Reference incident: demo/schema_drift/incident.json. |
| Guardrail | `gr:schema_drift/bmap:bureau.score@1.0.0`, compiled by belie/forge/compile.py from the template in taxonomy/schema_drift.yaml (`schema_constraint`, CEL `node.value_type == "integer"`), promoted only if belie/forge/gate.py returns PROMOTE (proofs A, B, C). |
| Schemas | schemas/incident-record.schema.json (incl. `provenance`), guardrail-node, verdict, forge-report. |

Known scope limits (verified against this repo on 15 Dec 2026, not hypothetical):

1. **Renamed attributes are not a pilot target.** The `schema_drift` trigger keys on declared type != observed type (taxonomy/schema_drift.yaml). A rename that keeps the type is not a type mismatch. The forged guardrail for the old node id then finds no input and returns CANNOT_EVALUATE with MISSING_INPUT (checked on a synthetic variant). That is a safe outcome but it is not classified as schema drift. A rename combined with a retype is detected as a retype.
2. **Attributes declared `number` are out of scope.** The classifier treats an integer as a valid `number`, but the guardrail template compares `node.value_type == "<declared_type>"` exactly, so a `number`-declared guardrail returns BLOCK on an integer value (checked). That would be a false positive. Fix the template before extending the pilot to such attributes. This repo does not change it.
3. **False positives for this guardrail are structural.** `value_type` is computed by the ledger writer from the raw value (docs/incident-record.md). A false positive therefore indicates a writer bug or a wrong declared type in the mapping, not a modelling error. The M3 test mostly checks the writer and the declared-type configuration across value variety.

## 3. Roles (generic titles)

| Role | Responsibility |
|---|---|
| Pilot Sponsor | Approves scope and sign-off; owns the decision to proceed or stop. |
| Pilot Lead | Runs the pilot day to day; owns the deviations log (section 12). |
| Data Steward | Selects and freezes the incident set and known-good set (section 5) **without running Belie on them first**. Confirms clean-room provenance (docs/clean-room-protocol.md). |
| Platform Engineer | Deploys the shadow evaluator with read-only access; proves the guarantees in section 4. |
| Independent Reviewer | Reviews Belie's proposed playbook for each episode in a read-only queue and records approve or reject with timestamps (feeds M2). Not the Platform Engineer. |
| Analyst | Runs the analysis exactly as pre-registered. Holds the results sealed until the data freeze in Week 4. |
| Compliance / Data Protection Officer | Approves the data handling and retention in section 10. Holds the leak procedure (docs/clean-room-protocol.md, section 8). |

One person may hold several roles in a small team, except: the Independent Reviewer is not the Platform Engineer, and the Analyst is not the Data Steward.

## 4. Shadow-mode guarantees

Each guarantee has a check that someone other than its implementer can run.

| ID | Guarantee | Check |
|---|---|---|
| G1 | **No write path.** The evaluator cannot change the fabric, the ledger, the host agent, or any decision. | Credentials given to the evaluator are read-only (Platform Engineer shows the grant list). Network egress from the evaluator is denied except to the read-only sources. scripts/run_pilot_replay.py writes only under `--out`; tests/test_shadow_guarantees.py checks that the data directory is byte-identical after a run. |
| G2 | **Guardrails observe and log only.** A BLOCK or CANNOT_EVALUATE verdict is recorded as *would-have* `on_verdict` (`quarantine_and_reconcile` / `refer_to_human`). The route is never executed, the decision is never held. | The host agent's pre-action hook is either absent or configured with `enforce=false` semantics (cf. `enforce` in demo/sim.py). Daily check: count of actions taken by the evaluator = 0. |
| G3 | **The cached-verified fallback is read-only and can never approve.** The fabric's `last_verified` value (belie/fabric.py) may be shown to a human for context. It is never an input to a verdict and never supports an approve. | tests/test_shadow_guarantees.py asserts that belie/guardrail.py, belie/classify.py and belie/forge/ never reference `last_verified`. Pilot-time check: no logged verdict has an input sourced from it (breach = kill K3). |
| G4 | **Tri-state is preserved.** A guardrail that cannot evaluate says so (CANNOT_EVALUATE with reason codes) and is never counted as PASS or as a false positive. | belie/guardrail.py contract; forge-gate proof C (28 probes in the demo; one set per required input here). |
| G5 | **Frozen inputs.** The incident set, the known-good set and the guardrail are not edited after the freeze. | Hashes in the freeze manifest (section 5); `verify_freeze` in scripts/run_pilot_replay.py fails the run on any difference. |
| G6 | **No personal data in pilot artefacts.** Records carry only the pseudonymous `case_ref` (^case_[0-9a-f]{16}$). | schemas/incident-record.schema.json pattern; scripts/cleanroom_check.py PII-shape scan. |

## 5. Replay set and known-good set

### 5.1 Past incidents (replay set), minimum 20

- **Minimum 20 episodes** of the target class, after excluding the origin incident (5.3). If fewer than 20 exist, the Data Steward may add fault-injected episodes **labelled `injected`**. If the total is still below 20, the pilot does not start. The set is never shrunk to fit.
- **Source.** Default in this repo: synthetic, from belie/synth.py (docs/clean-room-protocol.md, section 3). If an operating organisation runs the pilot on its own history, that data stays inside the organisation and never enters this repository; only aggregate results leave, after the organisation's written approval.
- **Selection rule (written before anyone looks at Belie output):** every incident in the look-back window whose ticket or ledger evidence shows an attribute-mapping type mismatch on the target mapping. Window length ASSUMPTION: as long as needed to reach 20, stated in the manifest. No cherry-picking: the Data Steward lists every candidate and the reason for any exclusion (duplicate, no timestamps, unverifiable).
- **Episode.** One drift episode = all incident records for the same node and the same declared-to-observed type change, from the first affected decision until the mapping is corrected or pinned. Episode boundaries are written by the Data Steward from ticket evidence, not derived from Belie output.
- **Required per episode:** an incident record valid against the schema (with `provenance`), and three baseline timestamps: `t_occur` (6.1), `t_ack_baseline`, `t_resolved_baseline` (6.2, 6.3). Episodes missing any timestamp are excluded and listed.
- **Freeze.** Write `manifest.json` (sha256 per file; format as produced by belie/synth.py), commit it, and tag the commit (section 7, Week 0). The replay harness refuses to run if any hash differs.

### 5.2 Known-good decisions, minimum 100

- Decisions that read the target mapping with the **declared type**, whose outcome is confirmed good: reviewer-confirmed, or no dispute or reversal for N days (N ASSUMPTION; docs/forge-gate.md uses 60 days in the demo corpus). They must not share a `decision_id` with any origin incident or replay incident (enforced by gate proof B for origin incidents).
- Sampled by a rule fixed before the freeze (for example: every k-th eligible decision by timestamp, or seeded random sampling with the seed recorded). Must include score-range edge values tagged `boundary` (gate requires at least 3).
- **n is fixed at the freeze and never extended after seeing results.** Recommended n = 100 (the target in section 6.4), larger if available. Larger n is strictly better evidence; see the table in 6.6.

### 5.3 Origin incident

The guardrail is forged from one **origin incident** that is excluded from the replay set. In the synthetic set this is index 0, so 24 generated incidents give 23 replay episodes. Using an origin incident inside the replay set would make M1 circular.

## 6. Pre-registered metrics (frozen before data is seen)

Freeze applies to this section, the freeze manifest, the code commit, and `BOOTSTRAP_SEED` in scripts/run_pilot_replay.py. A pass is declared only on the rules below. Changing any of it after the freeze is a deviation (section 12), reported next to the original result, never instead of it.

### 6.1 Common definitions

- **Episode**: section 5.1.
- **t_occur**: the `timestamp` (decision time) of the **earliest decision in the episode** whose read of the target mapping node has `value_type` different from its declared type. Derived from the ledger identically for both arms. (The business plan wording used "upstream change timestamp or injection time"; first affected decision is used here because it is derivable from the ledger for historical incidents, where the upstream change time is often not logged. If the true upstream change time is known it is recorded as a secondary field only.)
- **Units**: seconds; reported also in hours.
- **Statistic**: median (heavy-tailed durations). Mean is not used. p90 is reported, not tested.
- **Reduction** = 1 - median(treatment) / median(baseline), over the same episodes.
- **Interval**: paired percentile bootstrap, 10,000 resamples of episodes, seed 20261215, two-sided 95% (belie/stats.py, `paired_bootstrap_reduction_ci`).
- **Grades**: `PASS` = point-estimate rule met. `PASS_SUPPORTED` = point-estimate rule met **and** the interval or bound also clears the target. Only PASS_SUPPORTED supports a published claim of meeting the target; PASS means "not rejected".

### 6.2 M1: median time-to-acknowledge (MTTA) down at least 90%

| Field | Definition |
|---|---|
| Baseline value | `TTA_base = t_ack_baseline - t_occur`. `t_ack_baseline` = first time the existing process, human or automated, recorded the episode as a defect (ticket acknowledged, alert acknowledged, or reconciliation job flag). Copied into `outcome.detected_at` of the first incident record of the episode. |
| Baseline source | Ticketing / alerting history for the replay set, extracted by the Data Steward. For synthetic data: belie/synth.py `baseline_timing.json`, **an invented distribution** (6 to 72 h uniform), recorded in that file under `assumptions`. |
| Treatment value | `TTA_treat = t_flag - t_occur`, where `t_flag` = time the shadow evaluator first returned BLOCK for a decision in the episode. In replay, `t_flag - t_occur` is the measured evaluation latency (monotonic clock) because the guardrail is evaluated "as of" the decision (docs/forge-gate.md, proof A). In live shadow it is the real evaluation time minus decision time. |
| Missed episodes | An episode with no BLOCK gets `TTA_treat = +infinity` (counts against the median; not dropped). |
| Minimum n | 20 episodes (excluding the origin). |
| Rule | **PASS** if n >= 20 and reduction >= 0.90. **PASS_SUPPORTED** if also the bootstrap CI lower end >= 0.90. |

### 6.3 M2: median time-to-resolve (MTTR) down at least 50% (shadow proxy)

| Field | Definition |
|---|---|
| Baseline value | `TTR_base = t_resolved_baseline - t_occur`. Resolved = the existing process closed the episode **and** a verification step passed (mapping corrected or pinned, affected decisions reviewed or requeued). |
| Baseline source | Ticket closure with verification evidence, same extraction as M1. Synthetic: `baseline_timing.json` (invented: ack time plus 12 to 96 h). |
| Treatment value (proxy) | `TTR_treat = TTA_treat + R + V`. **R** = time from Belie's proposed playbook appearing in the read-only review queue to the Independent Reviewer's recorded approve (the **human approval step is kept**). **V** = measured time for the sandbox verification: replay the episode with the corrected input and confirm the guardrail returns PASS. Nothing is executed on production systems. |
| Label | Always reported as "MTTR proxy (shadow): reviewer latency on proposals; no action executed". It must not be quoted as a measured MTTR reduction. A true MTTR needs the write path, which this pilot forbids. |
| Caveat | R in a scheduled review session understates real queueing delay. R measured on live shadow episodes under normal queue conditions is reported separately and takes precedence where it exists. |
| Rule | **PASS** if n >= 20 and reduction >= 0.50. **PASS_SUPPORTED** if also the CI lower end >= 0.50. Without reviewer timestamps M2 is **NOT_MEASURED** and the overall result is INCOMPLETE. |

### 6.4 M3: false positives below 3% on at least 100 known-good decisions

| Field | Definition |
|---|---|
| Unit | One known-good decision from the frozen set (5.2). |
| False positive | The guardrail returns **BLOCK** on a known-good decision. CANNOT_EVALUATE is **not** a false positive but is reported (budget 0, the gate default; any occurrence triggers investigation). |
| Method | Evaluate every frozen known-good activation with belie/guardrail.py `evaluate_guardrail`. Count k = BLOCK, n = cases. |
| Baseline | None. The target is an absolute rate. |
| **Decision rule** | **PASS** if n >= 100 and k/n < 3%. For n = 100 that is **k <= 2**. For other n: largest k with k/n < 0.03 (n=150: 4; n=200: 5). **PASS_SUPPORTED** if also the exact one-sided 95% upper confidence limit is below 3%. For n = 100 that is **k = 0 only**. |
| Interval | Exact Clopper-Pearson, one-sided 95% (belie/stats.py `clopper_pearson_upper`; two-sided 95% upper end also reported). |

### 6.5 S1: zero silent-wrong in replay (safety condition)

A replay episode that is a confirmed defect but for which the guardrail returns **PASS** counts as silent-wrong. Target: 0. Any silent-wrong fails the pilot regardless of M1 to M3 (stop rule R1).

### 6.6 Statistical honesty

**3% on n = 100 is weak evidence.** Exact one-sided 95% upper limits (computed with belie/stats.py, cross-checked against scipy.stats.beta.ppf):

| Observed FP (k of n) | Point estimate | One-sided 95% upper | Two-sided 95% upper | Meaning |
|---|---|---|---|---|
| 0 of 100 | 0.0% | **2.95%** | 3.62% | Only outcome at n=100 where the bound is below 3% |
| 1 of 100 | 1.0% | 4.66% | 5.45% | Passes the point rule; true rate could plausibly be near 4.7% |
| 2 of 100 | 2.0% | 6.16% | 7.04% | Passes the point rule; true rate could plausibly exceed 6% |
| 3 of 100 | 3.0% | 7.57% | 8.52% | Fails (not < 3%) |
| 0 of 150 | 0.0% | 1.98% | 2.43% | |
| 0 of 300 | 0.0% | 0.99% | 1.22% | |

- The "rule of three" gives 3/100 = 3.00% for 0 of 100. The exact value is 2.95%; the two agree to within rounding at this size.
- Largest k that still gives a one-sided bound below 3%: n=100: 0; n=150: 0; n=200: 1; n=300: 3; n=500: 8.
- Therefore: **PASS at k = 1 or 2 means "not rejected", not "below 3%".** Publish "FP rate below 3%" only for PASS_SUPPORTED, and otherwise publish k, n and the bound.
- For M1 and M3 the guardrail is deterministic, so repeated runs on the same frozen data give the same verdicts. The statistical uncertainty is about *generalisation to other episodes and decisions*, not run-to-run noise.
- With n around 20 episodes the median reduction interval is wide. A PASS on point estimate with a CI lower end below target is reported as PASS, not PASS_SUPPORTED.
- Three endpoints are tested as a **conjunction** (all must pass), so no multiplicity correction is applied. Secondary analyses (p90, live-only episodes, per-drift-kind breakdown) are exploratory and labelled so.

### 6.7 Overall rule

Overall **PASS** only if M1, M2 and M3 each PASS (or PASS_SUPPORTED) **and** S1 = 0 **and** no kill criterion or stop rule in section 9 fired. Missing M2 timestamps give **INCOMPLETE**. Report the grade of each metric.

## 7. Timeline

Days are counted from T0 = start of Week 1. Calendar dates are filled in by the Pilot Lead at kickoff.

| Week | Days | Activities | Output |
|---|---|---|---|
| **0 Setup and freeze** | -7 to 0 | (1) Entry criteria (section 8) met and signed. (2) Install: `pip install -e ".[dev]"`, run `python -m pytest -q`. (3) Platform Engineer deploys the shadow evaluator with read-only access and demonstrates G1 to G3. (4) Data Steward assembles and freezes the replay set and the known-good set (section 5); clean-room check passes (docs/clean-room-protocol.md, section 6). (5) Dry run of scripts/run_pilot_replay.py on the synthetic set to prove the harness. (6) **Freeze**: commit this runbook, the manifest and the code; create a signed tag `pilot-prereg-v1`. Optionally also register on OSF Registries (https://osf.io/registries); its current template is not verified here. | Tag, manifest hash, signed entry checklist |
| **1 Replay phase** | 1 to 7 | Run the replay harness on the frozen sets: classify each episode, forge the guardrail from the origin incident, run the gate, evaluate all replay episodes and all known-good decisions. Independent Reviewer reviews proposals for each replay episode (M2 inputs). Live shadow evaluation starts on Day 1 and runs to Day 28. Analyst keeps `results.json` sealed. | Sealed replay results; first safety counters |
| **2 Live shadow, midpoint** | 8 to 14 | Weekly safety check only: G1 to G3 evidence, evaluator uptime, CANNOT_EVALUATE counts. **No metric peeking** beyond the stop rules in section 9. | Safety log |
| **3 Live shadow** | 15 to 21 | Continue. If, by Day 14, no live drift episode has occurred (likely: 2 to 6 per month is plausible and unknown, ASSUMPTION), the Pilot Lead may schedule **injected** drift episodes in a staging copy, labelled `injected`, per a plan fixed before Day 1. | Injection log (if used) |
| **4 Live shadow end and readout** | 22 to 28 | Day 28: data freeze (no further records). Analyst unseals and runs the pre-registered analysis. Reviewer timestamps for live episodes are collected. Readout meeting. Results table (section 11), deviations log, sign-off (section 12). | Readout report |

Live-shadow episodes are **secondary**: reported separately with their own n. They do not replace or top up the primary replay set, because the primary set is frozen.

## 8. Entry and exit criteria

**Entry (all required, signed by the roles shown):**

1. Sponsor approval of scope, in writing. If the pilot touches any organisation's own data: that organisation's written approval, and Compliance sign-off on section 10. (Sponsor, Compliance)
2. Clean-room attestation by every contributor (docs/clean-room-protocol.md, section 7) and a passing run of scripts/cleanroom_check.py on the frozen sets. (Data Steward)
3. >= 20 replay episodes and >= 100 known-good decisions frozen, hashes recorded. (Data Steward)
4. Shadow guarantees G1 to G3 demonstrated by someone other than the implementer. (Platform Engineer, Independent Reviewer)
5. `python -m pytest -q` passes on the frozen commit. (Platform Engineer)
6. Forge gate returns PROMOTE for the guardrail built from the origin incident. (Analyst)
7. Pre-registration tag created. (Pilot Lead)

**Exit (pilot ends when any holds):** Day 28 reached and the readout done; or a kill criterion in section 9 fired. Exit deliverables: filled results table, deviations log, sign-off, and a statement of whether each metric is PASS, PASS_SUPPORTED, FAIL or NOT_MEASURED. Nothing is promoted to enforcement as a result of this pilot. Moving from shadow to enforcement is a separate decision with its own criteria, not defined here.

## 9. Kill criteria and stop rules

**Kill (stop immediately, record, no restart without a new pre-registration):**

| ID | Condition |
|---|---|
| K1 | Any evidence of a write path: the evaluator or harness changed the fabric, ledger, host agent or a decision (G1 or G2 breached). |
| K2 | Any breach of the clean-room protocol, or any leak of non-public data into the repo or into published artefacts (docs/clean-room-protocol.md, section 8 runs in parallel). |
| K3 | Any verdict or proposal that used the cached-verified fallback (`last_verified`) as an input, or any case where it supported an approve (G3 breached). |
| K4 | The shadow hook is in the host decision path and ever delays or fails a production decision. |
| K5 | The Sponsor or Compliance withdraws approval. |

**Stop rules R1 to R4 (pilot result is called early, as FAIL):**

| ID | Condition |
|---|---|
| R1 | Silent-wrong >= 1 in the replay set (6.5). |
| R2 | k >= 3 false positives on n = 100 known-good decisions (M3 can no longer pass; for other n use the largest passing k). |
| R3 | Forge gate does not return PROMOTE for the guardrail on the frozen sets. |
| R4 | Freeze check fails (manifest hash mismatch) and cannot be explained by a documented deviation. |

**Not allowed:** stopping early because the metrics look good; extending the pilot because they do not; adding or removing episodes after the freeze; tuning the guardrail or taxonomy after seeing results. A changed guardrail or rule is a **new pilot version** with a new pre-registration; the old result stays published.

## 10. Data and retention

- **Pilot artefacts in this repository** contain only synthetic or public-source-anonymised records with pseudonymous `case_ref` and no personal data (G6). Retention: indefinite, as ordinary repository content.
- **If an operating organisation supplies its own incident history,** that data is processed only inside the organisation's environment. Raw copies, ticket exports and ledger extracts are retained only for the pilot and the period the organisation's policy requires: **retention period: set by the operating organisation's Compliance / Data Protection Officer** (this repo does not set one; see the retention note in [README.md](../README.md#what-it-is-not)). Access list, storage location and deletion date are recorded in the pre-registration before Week 0 ends.
- Values such as scores can be personal data. Treat any ledger copy as personal data under the applicable law (for India, the DPDP Act, 2023; confirm obligations with counsel, they are not summarised here).
- What may leave the organisation: aggregate metrics (the section 11 table) and the frozen runbook, after written approval. Not record-level data, system names, volumes or customer names.
- Retain indefinitely, because they contain no personal data: this runbook at the tag, the manifest and its hash, the code commit, results.json and results.md, the deviations log.

## 11. Reporting template

Copy into the readout. scripts/run_pilot_replay.py writes `results.json` and a pre-filled `results.md`.

```markdown
### Pilot results: <pilot id>, <start date> to <end date> (IST)
Data origin: <synthetic_generated | injected | real, organisation's own data>   Pre-registration tag: <tag>   Code commit: <sha>
Episodes: <n replay> (+ <n live> live, <n injected> injected)   Known-good decisions: <n>   Manifest hash: <sha256>

| Metric | Target | Observed | n | 95% interval / bound | Grade | Pass/fail |
|---|---|---|---|---|---|---|
| M1 median time-to-acknowledge reduction | >= 90% | <x%> (median <base> -> <treat>) | <n> | CI <lo%> to <hi%> | <PASS / PASS_SUPPORTED / FAIL> | <pass/fail> |
| M2 median time-to-resolve reduction (shadow proxy) | >= 50% | <x%> or NOT_MEASURED | <n> | CI <lo%> to <hi%> | <grade> | <pass/fail> |
| M3 false positives on known-good decisions | < 3% (n=100: k <= 2) | <k>/<n> = <x%> | <n> | one-sided 95% upper <y%> | <grade> | <pass/fail> |
| S1 silent-wrong in replay | 0 | <k> | <n> | n/a | n/a | <pass/fail> |

Overall: <PASS | FAIL | INCOMPLETE>.   Known-good CANNOT_EVALUATE: <k> (not counted as FP).
Missed episodes (no BLOCK): <k>.   Misclassified replay episodes: <k>.
Kill / stop rules fired: <none | list>.
Deviations from the pre-registration: <none | see log>.
Caveats that must travel with these numbers: M1 is detection latency by construction; M2 is a proxy; data origin is <...>.
```

Per-episode table (appendix): `episode_id, incident_id, class, verdict, TTA_base_s, TTA_treat_s, label (replay | live | injected)`.

## 12. Deviations log and sign-off

**Deviations log.** Append only. Each entry: date (IST), what changed, why, who approved, which metric it affects. The frozen text above is never edited; amendments go here and are reported beside the original result.

| # | Date (IST) | Change | Reason | Approved by | Metrics affected |
|---|---|---|---|---|---|
| | | | | | |

**Sign-off.** Name and date for each; a signature means "I have read the results and deviations and agree this summary is accurate", not "I endorse production use".

| Role | Name | Date (IST) | Signature | Comments |
|---|---|---|---|---|
| Pilot Sponsor | | | | |
| Pilot Lead | | | | |
| Data Steward | | | | |
| Platform Engineer | | | | |
| Independent Reviewer | | | | |
| Analyst | | | | |
| Compliance / Data Protection Officer | | | | |

## 13. Commands

Run from the repo root. Windows (cmd): use `.venv\Scripts\activate`; the rest is identical.

```
python -m venv .venv
source .venv/bin/activate            # Windows cmd: .venv\Scripts\activate
pip install -e ".[dev]"
python -m pytest -q

# dry run on synthetic data (generator is seeded: same seed, same bytes)
python -m belie.synth --seed 20261215 --incidents 24 --known-good 120 --out synthetic_data/seed-20261215
python scripts/cleanroom_check.py --no-denylist synthetic_data/seed-20261215
python scripts/run_pilot_replay.py --data synthetic_data/seed-20261215 --out pilot_results
# with Independent Reviewer timestamps: add  --reviewer-times reviewer_times.json
#   {"<incident_id>": {"review_seconds": 0, "verify_seconds": 0}, ...}
```

Exit codes of the harness: 0 overall PASS; 1 a metric failed or M2 not measured; 2 freeze check failed; 3 forge gate did not PROMOTE.

On the synthetic set the dry run reports M1 PASS_SUPPORTED (by construction), M3 0 of 120 with a one-sided 95% upper limit of 2.47%, M2 NOT_MEASURED, overall INCOMPLETE. That output proves the harness works; it is not a pilot result.

## 14. Open items for the operating organisation

- Choose the one agent and confirm its ticket history has acknowledged and resolved timestamps (ASSUMPTION: check they exist before Week 0).
- Fix N (days without dispute) for "confirmed good".
- Set the retention period and access list (section 10).
- Decide whether reviewer latency R can be measured on live episodes, since replay-session R is a lower bound.
- Extend the guardrail template for `number`-declared attributes before widening scope (section 2, limit 2).

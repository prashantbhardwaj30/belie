# Belie tracer

![status: research prototype — not production](https://img.shields.io/static/v1?label=status&message=research%20prototype%20%E2%80%94%20not%20production&color=orange) [![CI](https://github.com/prashantbhardwaj30/belie/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/prashantbhardwaj30/belie/actions/workflows/ci.yml)

**Status: research prototype — not production.**

Author: Prashant Bhardwaj.

Research prototype of an open-source tracer for AI agents in credit-decision workflows. It records what an agent **believed** when it acted, diffs that against what a versioned context fabric **showed** at that moment, and classifies the difference with deterministic rules. No LLM is used in classify, forge or evaluate. All data in this repo is fictional.

**Status: research prototype, not production.** There are no empirical results yet. Everything below compares design, not measured effectiveness.

## The primitive: belief-state diffing

Each decision is logged with its belief state: the node versions and types the agent assumed, and whether each assumption was checked or only assumed (`belief_state` in [schemas/incident-record.schema.json](schemas/incident-record.schema.json)). The ledger writer records what the fabric actually returned (`value_type`, record version, source watermark). Failure classes are then defined as CEL rules over the **difference** ([taxonomy/](taxonomy/)). Example: a bureau attribute mapping is declared `integer`, the feed sends `"750-A"`, the agent's lenient parse keeps 750 and approves. Nothing crashes. The diff (declared `integer`, observed `string`) classifies it as `schema_drift`, with no model call.

What is and is not implemented: the reference fabric is a small in-memory store with record versions, as-of times and source watermarks ([belie/fabric.py](belie/fabric.py)). A full bitemporal store is the design target, not part of this repo. Novelty is **not established**. Closest work found, from abstracts only and a limited search: CodeTracer (arXiv 2604.11641) reconstructs agent state transitions and localises failure onset in coding agents; BeliefShift (arXiv 2603.23848) benchmarks belief consistency of conversational agents over time. Neither appears to diff a declared, versioned belief against a versioned data store, but absence in a limited search is not proof.

## The failure-to-guardrail loop (integration, not invention)

    CAPTURE  incident record -> ledger      CLASSIFY  CEL rules, precedence, human triage
    FORGE    template -> candidate guardrail -> 3-proof gate (belie/forge/gate.py)
    EMBED    guardrail node next to the data it constrains, with lineage to the incident

Each stage is a known idea: incident capture, classification, guardrail synthesis, gating. Prior art that already covers parts of the loop: Reflexion (arXiv 2303.11366, verbal reflection from failures), EVOLVE (arXiv 2611.02516, cumulative guardrail tools **with an audit step**), AgentGuard (arXiv 2609.16287, guardrails learned from coding-agent failure traces). The design choices here are a tri-state verdict (PASS, BLOCK, CANNOT_EVALUATE), a gate whose proofs are "fires on the defect / silent on known-good cases / declares when it cannot evaluate", and storing guardrails in the same graph as the data. No advantage over those is measured. See [docs/differentiation.md](docs/differentiation.md) for the full table, corrections and uncertainties.

## Quickstart

    git clone https://github.com/prashantbhardwaj30/belie.git
    cd belie
    python -m venv .venv
    source .venv/bin/activate          # Windows cmd: .venv\Scripts\activate
    pip install -e ".[dev]"            # Python 3.11+; jsonschema, pyyaml, cel-python (>=0.5,<0.6)
    python -m pytest -q
    python demo/replay.py              # stale-income incident, CAPTURE to BEFORE/AFTER, offline
    python -m belie.synth --seed 20261215 --incidents 24 --known-good 120 --out synthetic_data/seed-20261215
    python scripts/run_pilot_replay.py --data synthetic_data/seed-20261215 --out pilot_results

The last command, `scripts/run_pilot_replay.py`, exits with code 1 and prints `Overall: **INCOMPLETE**` on this synthetic data by design. Metric M2 needs real labelled data with independent reviewer timestamps. See [docs/pilot-runbook.md](docs/pilot-runbook.md).

## Example output

Trimmed output from `python demo/replay.py` on the fictional stale-income incident:

```text
=== 1 CAPTURE ===
  actual=approve expected=refer severity=silent_wrong detected_by=human_review
=== 2 CLASSIFY ===
  failure_class=stale_context confidence=definite secondary=[]
=== 4 FORGE (three-proof gate) ===
  A fires on defect:        PASS  verdict=BLOCK ['CONSTRAINT_FALSE']
  B silent on known-good:   PASS  40 cases (4 boundary) counts={'PASS': 40, 'BLOCK': 0, 'CANNOT_EVALUATE': 0}
  C declares can't-evaluate: PASS  28/28 probes -> CANNOT_EVALUATE with expected reason
  decision=PROMOTE report_hash=a0d4b69550ad06a5...
=== 6 BEFORE / AFTER ===
  BEFORE (no guardrail): verdict=approve income_used=80000 FOIR=0.4625 (max 0.5)
  AFTER, same stale state: guardrail BLOCK ['CONSTRAINT_FALSE'] -> route=refresh_and_requeue
  AFTER refresh + requeue: guardrail PASS -> verdict=refer income_used=60000 FOIR=0.6167
  AFTER, watermark feed down: guardrail CANNOT_EVALUATE ['NULL_INPUT'] -> route=fallback_verified_readonly_then_refer (never a silent PASS)
RESULT: OK
```

## What it is not

- Not a service or a production guardrail: the fabric is in-memory and the ledger is a JSON file.
- Not validated on real incidents or real bureau data. Synthetic results show the software runs, nothing more.
- Not general agent safety. It targets operational failures in credit workflows (five classes in [docs/taxonomy.md](docs/taxonomy.md)).
- Not a replacement for dbt contracts, Great Expectations or Soda at the pipeline boundary; it adds only the agent-side belief comparison.
- Not compliance or legal advice. Ledger values can be personal data; retention and access rules come from your compliance function, not this repo.

## Documentation

- [docs/pilot-runbook.md](docs/pilot-runbook.md): 4-week shadow-mode pilot, pre-registered metrics, stop rules.
- [docs/clean-room-protocol.md](docs/clean-room-protocol.md): synthetic or public-source data only; checklist and review gate.
- [docs/incident-record.md](docs/incident-record.md), [docs/taxonomy.md](docs/taxonomy.md), [docs/forge-gate.md](docs/forge-gate.md), [docs/embed.md](docs/embed.md), [docs/differentiation.md](docs/differentiation.md), [docs/demo-script.md](docs/demo-script.md)

## License

Licensed under the [Apache License, Version 2.0](LICENSE). Copyright 2026 Prashant Bhardwaj.

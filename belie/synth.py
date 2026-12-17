"""Seeded, reproducible synthetic data for the schema-drift pilot (docs/clean-room-protocol.md, section 3).

Everything is derived from sha256(seed, labels), not from a global RNG, the wall clock or the environment,
so the same (seed, GENERATOR_VERSION) gives byte-identical output on any machine. Every value is fictional.

CLI (run from the repo root):
    python -m belie.synth --seed 20261215 --incidents 24 --known-good 120 --out synthetic_data/seed-20261215

Scope: one bureau attribute mapping (bmap:bureau.score, declared integer) that arrives retyped. Attributes
declared "number" are out of scope on purpose; see docs/pilot-runbook.md, section 2.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import ROOT
from .util import canonical_json, fmt_ts

GENERATOR_VERSION = "1.0.0"
SCRIPT = "belie/synth.py"
NODE_ID = "bmap:bureau.score"
EPOCH = datetime(2026, 1, 5, 4, 0, 0, tzinfo=timezone.utc)   # fixed; never the wall clock
DRIFT_KINDS = ("suffix_letter", "numeric_string", "decimal_number", "padded_string")
TEMPLATE = ROOT / "demo" / "schema_drift" / "incident.json"

# Timing assumptions for the SYNTHETIC baseline. These are assumptions, not observations; see the runbook.
TTA_HOURS = (6.0, 72.0)          # t_ack_baseline - t_occur, uniform
TTR_EXTRA_HOURS = (12.0, 96.0)   # t_resolved_baseline - t_ack_baseline, uniform


def _u(seed: int, *labels: object) -> float:
    """Deterministic float in [0, 1)."""
    h = hashlib.sha256((str(seed) + ":" + ":".join(map(str, labels))).encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**64


def _int(seed: int, lo: int, hi: int, *labels: object) -> int:
    return lo + int(_u(seed, *labels) * (hi - lo + 1))


def _hex(seed: int, n: int, *labels: object) -> str:
    return hashlib.sha256((str(seed) + ":hex:" + ":".join(map(str, labels))).encode()).hexdigest()[:n]


def _json_type(v: object) -> str:
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "boolean"
    if isinstance(v, int):
        return "integer"
    if isinstance(v, float):
        return "number"
    return "string" if isinstance(v, str) else "object"


def _drifted(kind: str, score: int, seed: int, index: int) -> object:
    if kind == "suffix_letter":
        return f"{score}-" + "ABCD"[_int(seed, 0, 3, "suffix", index)]
    if kind == "numeric_string":
        return str(score)
    if kind == "decimal_number":
        return score + 0.5
    if kind == "padded_string":
        return f" {score}"
    raise ValueError(kind)


def _times(seed: int, index: int) -> dict:
    t_occur = EPOCH + timedelta(hours=37 * index + _int(seed, 0, 12, "jitter", index), minutes=_int(seed, 0, 59, "min", index),
                                seconds=_int(seed, 0, 59, "sec", index))
    tta = TTA_HOURS[0] + _u(seed, "tta", index) * (TTA_HOURS[1] - TTA_HOURS[0])
    ttr = tta + TTR_EXTRA_HOURS[0] + _u(seed, "ttr", index) * (TTR_EXTRA_HOURS[1] - TTR_EXTRA_HOURS[0])
    sec = lambda h: timedelta(seconds=round(h * 3600))  # noqa: E731
    return {"t_occur": t_occur, "t_ack": t_occur + sec(tta), "t_resolved": t_occur + sec(ttr)}


def incident(seed: int, index: int) -> dict:
    """Index-th synthetic schema-drift incident. Pure function of (seed, index, GENERATOR_VERSION)."""
    inc = copy.deepcopy(json.loads(TEMPLATE.read_text(encoding="utf-8")))
    tm = _times(seed, index)
    t0, ack = tm["t_occur"], tm["t_ack"]
    kind = DRIFT_KINDS[index % len(DRIFT_KINDS)]
    score = _int(seed, 300, 900, "score", index)
    income = _int(seed, 40, 200, "income", index) * 1000
    emi = _int(seed, 0, 15, "emi", index) * 1000
    case_ref = "case_" + _hex(seed, 16, "case", index)
    value = _drifted(kind, score, seed, index)
    foir = round((emi + 12000) / income, 4)
    ts = fmt_ts

    inc["incident_id"] = f"INC-{ack:%Y%m%d}-{9000 + index:04d}"
    inc["timestamp"] = ts(t0)
    inc["agent_version"] = f"0.9.{index % 10}"
    inc["decision_id"] = f"DEC-{t0:%Y%m%d}-{9000000 + index:07d}"
    inc["case_ref"] = case_ref
    inc["context_snapshot"]["fabric_version"] = f"fv-{100000 + index:06d}"
    for r in inc["context_snapshot"]["reads"]:
        if r["entity_ref"] is not None:
            r["entity_ref"] = case_ref
        r["read_at"] = ts(t0 - timedelta(seconds=4))
        r["freshness"]["as_of"] = ts(t0 - timedelta(hours=_int(seed, 1, 48, "asof", index, r["node_id"])))
        r["source"]["watermark_at"] = ts(t0 - timedelta(hours=_int(seed, 1, 12, "wm", index, r["node_id"])))
        if r["node_id"] == "feat:applicant.monthly_income":
            r["value"] = income
        elif r["node_id"] == "feat:applicant.existing_emi_total":
            r["value"] = emi
        elif r["node_id"] == NODE_ID:
            r["value"], r["value_type"] = value, _json_type(value)
            r["node_version"] = f"4.{index % 5}.0"
            r["source"]["record_version"] = r["source"]["watermark_version"] = f"b{t0:%Y%m%d}-{index:02d}"
    thr = inc["belief_state"]["thresholds"]
    thr[0]["observed_value"] = foir
    thr[1]["observed_value"] = value
    inc["belief_state"]["assumptions"][0]["statement"] = (
        f"Bureau score is an integer per mapping v{4}.{index % 5}.0; non-numeric characters are ignored if they appear.")
    inc["action_taken"]["amount_inr"] = _int(seed, 1, 12, "amt", index) * 50000
    inc["outcome"]["detected_at"] = ts(ack)
    inc["expected_vs_actual"]["deltas"][0]["actual"] = _json_type(value)
    inc["lineage"]["trace_id"] = _hex(seed, 32, "trace", index)
    inc["provenance"] = {"origin": "synthetic_generated", "protocol_version": "1",
                         "generator": {"script": SCRIPT, "generator_version": GENERATOR_VERSION, "seed": seed, "index": index}}
    return inc


def baseline_row(seed: int, index: int) -> dict:
    tm = _times(seed, index)
    inc = incident(seed, index)
    return {"episode_id": f"EP-{index:03d}", "incident_id": inc["incident_id"], "decision_id": inc["decision_id"],
            "t_occur": fmt_ts(tm["t_occur"]), "t_ack_baseline": fmt_ts(tm["t_ack"]), "t_resolved_baseline": fmt_ts(tm["t_resolved"]),
            "baseline_source": "synthetic_assumed_distribution"}


def known_good(seed: int, index: int) -> dict:
    """Index-th known-good decision: the mapping arrived as the declared type. Shape = forge-gate corpus case."""
    now = EPOCH + timedelta(hours=11 * index + _int(seed, 0, 10, "kgjit", index), minutes=_int(seed, 0, 59, "kgmin", index))
    boundary = {0: 300, 1: 900, 2: 301}.get(index)       # score-range edges (illustrative range, not a bureau claim)
    score = boundary if boundary is not None else _int(seed, 300, 900, "kgscore", index)
    return {"case_id": f"kg-{index:03d}", "decision_id": f"DEC-{now:%Y%m%d}-{8000000 + index:07d}",
            "case_ref": "case_" + _hex(seed, 16, "kgcase", index), "tags": ["boundary"] if boundary is not None else [],
            "score": score, "activation": {"now": fmt_ts(now), "node": {"value_type": _json_type(score)}}}


def corpus(seed: int, n: int) -> dict:
    return {"corpus_id": f"kg.synthetic.{NODE_ID}.seed{seed}", "node_id": NODE_ID,
            "selection_criteria": "synthetic decisions whose mapping value arrived as the declared type (integer)",
            "provenance": {"origin": "synthetic_generated", "protocol_version": "1",
                           "generator": {"script": SCRIPT, "generator_version": GENERATOR_VERSION, "seed": seed, "index": 0}},
            "cases": [known_good(seed, i) for i in range(n)]}


def generate(seed: int, n_incidents: int, n_known_good: int, out: Path) -> dict:
    out = Path(out)
    (out / "incidents").mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {}

    def put(rel: str, obj: object) -> None:
        text = json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
        (out / rel).write_text(text, encoding="utf-8")
        files[rel] = hashlib.sha256(text.encode("utf-8")).hexdigest()

    for i in range(n_incidents):
        put(f"incidents/{incident(seed, i)['incident_id']}.json", incident(seed, i))
    put("known_good_corpus.json", corpus(seed, n_known_good))
    put("baseline_timing.json", {
        "baseline_source": "synthetic_assumed_distribution",
        "assumptions": {"tta_hours_uniform": list(TTA_HOURS), "ttr_extra_hours_uniform": list(TTR_EXTRA_HOURS),
                        "note": "Invented to exercise the pipeline. Not an observation of any real organisation."},
        "episodes": [baseline_row(seed, i) for i in range(n_incidents)]})
    manifest = {"generator_version": GENERATOR_VERSION, "script": SCRIPT, "seed": seed, "n_incidents": n_incidents,
                "n_known_good": n_known_good, "files_sha256": dict(sorted(files.items()))}
    manifest["manifest_hash"] = hashlib.sha256(canonical_json(manifest).encode()).hexdigest()
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--incidents", type=int, default=24)
    ap.add_argument("--known-good", type=int, default=120)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    m = generate(a.seed, a.incidents, a.known_good, a.out)
    print(f"wrote {m['n_incidents']} incidents, {m['n_known_good']} known-good cases to {a.out}; manifest_hash={m['manifest_hash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

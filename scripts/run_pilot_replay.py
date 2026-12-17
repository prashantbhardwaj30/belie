"""Replay-phase harness for docs/pilot-runbook.md (sections 5 and 6). Offline, no network, no LLM.

    python -m belie.synth --seed 20261215 --incidents 24 --known-good 120 --out synthetic_data/seed-20261215
    python scripts/run_pilot_replay.py --data synthetic_data/seed-20261215 --out pilot_results

Reads a frozen data directory (manifest.json, incidents/*.json, known_good_corpus.json, baseline_timing.json),
verifies every file hash against the manifest (the freeze check), forges the guardrail from ONE origin
incident (excluded from the replay set), then evaluates the replay set and the known-good corpus exactly as
the pre-registered metrics define. Nothing is written back anywhere except --out.

Exit codes: 0 = overall PASS, 1 = at least one metric FAIL or not measured, 2 = freeze check failed,
3 = guardrail was not PROMOTEd by the forge gate (stop rule R3).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from belie import stats  # noqa: E402
from belie.classify import classify, load_taxonomy  # noqa: E402
from belie.forge.compile import build_activation, compile_guardrail  # noqa: E402
from belie.forge.gate import run_gate  # noqa: E402
from belie.guardrail import BLOCK, CANNOT_EVALUATE, PASS, evaluate_guardrail  # noqa: E402
from belie.schemas import validate  # noqa: E402

BOOTSTRAP_SEED = 20261215      # pre-registered; do not change after the freeze
TARGETS = {"M1_mtta_reduction": 0.90, "M2_mttr_reduction": 0.50, "M3_fp_rate_below": 0.03}
MIN_EPISODES, MIN_KNOWN_GOOD = 20, 100


def _ts(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def verify_freeze(data: Path) -> list[str]:
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    bad = []
    for rel, digest in manifest["files_sha256"].items():
        p = data / rel
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            bad.append(rel)
    on_disk = {str(p.relative_to(data)).replace("\\", "/") for p in (data / "incidents").glob("*.json")}
    bad += sorted(f"unlisted:{f}" for f in on_disk - set(manifest["files_sha256"]))
    return bad


def run(data: Path, out: Path, origin_index: int = 0, reviewer_times: dict | None = None) -> tuple[dict, int]:
    bad = verify_freeze(data)
    if bad:
        return {"error": "freeze check failed", "files": bad}, 2
    incidents = [json.loads(p.read_text(encoding="utf-8")) for p in sorted((data / "incidents").glob("*.json"))]
    corpus = json.loads((data / "known_good_corpus.json").read_text(encoding="utf-8"))
    timing = {e["incident_id"]: e for e in json.loads((data / "baseline_timing.json").read_text(encoding="utf-8"))["episodes"]}
    for inc in incidents:
        validate("incident-record", inc)

    def idx(i: dict) -> int | None:
        return i.get("provenance", {}).get("generator", {}).get("index")

    origin = next(i for i in incidents if idx(i) == origin_index)
    replay = [i for i in incidents if i is not origin]

    tax = {c["id"]: c for c in load_taxonomy()}
    cls = classify(origin, [], list(tax.values()))
    node = compile_guardrail(origin, cls, tax[cls["failure_class"]], owner="team.pilot", created_at="2026-01-01T00:00:00Z")
    report = run_gate(node, [origin], corpus)
    if report["decision"] != "PROMOTE":
        return {"error": "forge gate rejected the guardrail", "reasons": report["rejection_reasons"]}, 3

    episodes, tta_base, tta_treat, silent_wrong, misclassified = [], [], [], 0, 0
    for inc in replay:
        t_occur = _ts(inc["timestamp"])
        base_s = (_ts(timing[inc["incident_id"]]["t_ack_baseline"]) - t_occur).total_seconds()
        r = classify(inc, [], list(tax.values()))
        t0 = time.perf_counter()
        v = evaluate_guardrail(node, build_activation(node, inc))
        latency = time.perf_counter() - t0
        flagged = v["verdict"] == BLOCK
        silent_wrong += v["verdict"] == PASS
        misclassified += r["failure_class"] != "schema_drift"
        tta_base.append(base_s)
        tta_treat.append(latency if flagged else float("inf"))
        episodes.append({"incident_id": inc["incident_id"], "class": r["failure_class"], "verdict": v["verdict"],
                         "tta_baseline_s": base_s, "tta_treatment_s": latency if flagged else None})

    m1 = stats.reduction_decision(tta_base, tta_treat, TARGETS["M1_mtta_reduction"], BOOTSTRAP_SEED, MIN_EPISODES)
    m1["detected"], m1["unit"] = sum(e["verdict"] == BLOCK for e in episodes), "seconds"

    if reviewer_times:
        ttr_base = [(_ts(timing[e["incident_id"]]["t_resolved_baseline"]) - _ts(next(i for i in replay if i["incident_id"] == e["incident_id"])["timestamp"])).total_seconds() for e in episodes]
        ttr_treat = [t + reviewer_times[e["incident_id"]]["review_seconds"] + reviewer_times[e["incident_id"]]["verify_seconds"]
                     for t, e in zip(tta_treat, episodes)]
        m2 = stats.reduction_decision(ttr_base, ttr_treat, TARGETS["M2_mttr_reduction"], BOOTSTRAP_SEED, MIN_EPISODES)
        m2["label"] = "proxy: reviewer latency measured on proposals only; no action executed"
    else:
        m2 = {"decision": "NOT_MEASURED", "reason": "no reviewer timestamps supplied (--reviewer-times)"}

    verdicts = [evaluate_guardrail(node, c["activation"])["verdict"] for c in corpus["cases"]]
    m3 = stats.fp_decision(verdicts.count(BLOCK), len(verdicts), TARGETS["M3_fp_rate_below"], MIN_KNOWN_GOOD)
    m3["cannot_evaluate_on_known_good"] = verdicts.count(CANNOT_EVALUATE)

    s1 = {"silent_wrong": silent_wrong, "decision": "PASS" if silent_wrong == 0 else "FAIL"}
    ok = {"PASS", "PASS_SUPPORTED"}
    overall = "PASS" if (m1["decision"] in ok and m2["decision"] in ok and m3["decision"] in ok and s1["decision"] == "PASS") else \
        "INCOMPLETE" if "NOT_MEASURED" in (m2["decision"],) and m1["decision"] in ok and m3["decision"] in ok and s1["decision"] == "PASS" else "FAIL"
    data_label = next(iter({i["provenance"]["origin"] for i in incidents}), "unknown")
    result = {"data_origin": data_label, "n_replay_episodes": len(replay), "origin_incident": origin["incident_id"],
              "guardrail": node["node_id"] + "@" + node["version"], "forge_report_hash": report["report_hash"],
              "misclassified_replay_episodes": misclassified, "M1": m1, "M2": m2, "M3": m3, "S1_zero_silent_wrong": s1,
              "overall": overall, "episodes": episodes}
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    (out / "results.md").write_text(render_md(result), encoding="utf-8")
    return result, 0 if overall == "PASS" else 1


def _pct(x: float) -> str:
    return f"{100 * x:.2f}%"


def render_md(r: dict) -> str:
    m1, m2, m3, s1 = r["M1"], r["M2"], r["M3"], r["S1_zero_silent_wrong"]
    m2_obs = "not measured" if m2["decision"] == "NOT_MEASURED" else f"{_pct(m2['reduction'])} (CI {_pct(m2['ci95_low'])} to {_pct(m2['ci95_high'])})"
    pf = lambda d: "PASS" if d in ("PASS", "PASS_SUPPORTED") else "FAIL" if d == "FAIL" else "NOT MEASURED"  # noqa: E731
    return f"""# Pilot results (generated by scripts/run_pilot_replay.py)

Data origin: {r['data_origin']}. Replay episodes: {r['n_replay_episodes']}. Origin incident (excluded from replay): {r['origin_incident']}.
Guardrail: {r['guardrail']} (forge report {r['forge_report_hash'][:16]}...).
If the data origin is synthetic, M1 is a by-construction detection-latency result and M2 is not measured; see docs/pilot-runbook.md, section 6.

| Metric | Target | Observed | n | Evidence grade | Pass/fail |
|---|---|---|---|---|---|
| M1 median time-to-acknowledge reduction | >= 90% | {_pct(m1['reduction'])} (95% CI {_pct(m1['ci95_low'])} to {_pct(m1['ci95_high'])}); detected {m1['detected']}/{m1['n_episodes']} | {m1['n_episodes']} | {m1['decision']} | {pf(m1['decision'])} |
| M2 median time-to-resolve reduction (proxy) | >= 50% | {m2_obs} | {m2.get('n_episodes', 0)} | {m2['decision']} | {pf(m2['decision'])} |
| M3 false-positive rate on known-good decisions | < 3% | {m3['k']}/{m3['n']} = {_pct(m3['observed_rate'])}; one-sided 95% upper bound {_pct(m3['upper_95_one_sided'])} | {m3['n']} | {m3['decision']} | {pf(m3['decision'])} |
| S1 silent-wrong in replay | 0 | {s1['silent_wrong']} | {r['n_replay_episodes']} | n/a | {s1['decision']} |

Overall: **{r['overall']}**. Known-good CANNOT_EVALUATE count: {m3['cannot_evaluate_on_known_good']} (reported, not counted as FP).
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--origin-index", type=int, default=0)
    ap.add_argument("--reviewer-times", type=Path, help='JSON: {"<incident_id>": {"review_seconds": n, "verify_seconds": n}}')
    a = ap.parse_args(argv)
    rt = json.loads(a.reviewer_times.read_text(encoding="utf-8")) if a.reviewer_times else None
    result, code = run(a.data, a.out, a.origin_index, rt)
    if code in (2, 3):
        print(json.dumps(result, indent=2), file=sys.stderr)
    else:
        print((a.out / "results.md").read_text(encoding="utf-8"))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

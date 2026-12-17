"""Deterministically generate the known-good corpus for the stale-income guardrail (fictional data).

In production this corpus is derived from Behavior Ledger decision records whose outcome was confirmed
good (see docs/forge-gate.md), mapped through the guardrail's replay.input_map.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def ts(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def build() -> dict:
    base = datetime(2026, 11, 2, 5, 30, tzinfo=timezone.utc)
    ages = [2, 30, 96, 200, 350, 480, 600, 650]        # hours since fabric sync, all < 720h SLA
    boundary = {7: (719, 3), 15: (718, 23), 23: (1, 23), 31: (700, 0)}  # (node age h, watermark age h)
    cases = []
    for i in range(40):
        now = base + timedelta(hours=17 * i)
        node_age, wm_age = boundary.get(i, (ages[i % len(ages)], i % 20))
        rv = f"r{1 + (i % 6)}"
        cases.append({
            "case_id": f"kg-{i:03d}",
            "decision_id": f"DEC-{now:%Y%m%d}-{1000 + i:07d}",
            "case_ref": "case_" + hashlib.sha256(f"belie-demo-{i}".encode()).hexdigest()[:16],
            "tags": ["boundary"] if i in boundary else [],
            "activation": {
                "now": ts(now),
                "node": {"as_of": ts(now - timedelta(hours=node_age)), "source_record_version": rv},
                "source": {"watermark_version": rv, "watermark_at": ts(now - timedelta(hours=wm_age))},
            },
        })
    return {
        "corpus_id": "kg.stale_context.monthly_income.v1",
        "selection_criteria": "loan.approve decisions reading feat:applicant.monthly_income; outcome confirmed by "
                              "reviewer or 60 days without dispute; fabric record_version == source version at decision time",
        "cases": cases,
    }


if __name__ == "__main__":
    out = HERE / "known_good_corpus.json"
    out.write_text(json.dumps(build(), indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}", file=sys.stderr)

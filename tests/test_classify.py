import copy

import pytest

from belie.classify import classify, load_taxonomy, to_record
from belie.schemas import validate


def test_taxonomy_has_five_classes_with_unique_precedence():
    ids = [c["id"] for c in load_taxonomy()]
    assert ids == ["cascade", "schema_drift", "stale_context", "overprivileged_call", "threshold_violation"]


@pytest.mark.parametrize("expected", ["stale_context", "schema_drift", "overprivileged_call",
                                      "threshold_violation", "cascade", "unclassified"])
def test_each_fixture_classifies(class_fixtures, expected):
    inc, flagged = class_fixtures[expected]
    res = classify(inc, flagged)
    assert res["failure_class"] == expected
    assert res["confidence"] == "definite"
    if expected == "unclassified":
        assert res["route"] == "hitl_triage" and res["playbook"] is None
    else:
        assert res["route"] == "playbook"
    rec = copy.deepcopy(inc)
    rec["failure_class"], rec["classification"] = res["failure_class"], to_record(res)
    validate("incident-record", rec)


def test_cascade_needs_flagged_upstream(class_fixtures):
    inc, _ = class_fixtures["cascade"]
    assert classify(inc, [])["failure_class"] != "cascade"


def test_schema_drift_wins_and_threshold_rule_error_is_recorded(schema_drift_incident):
    res = classify(schema_drift_incident)
    assert res["failure_class"] == "schema_drift"
    assert res["bindings"]["declared_type"] == "integer"
    # threshold rule cannot compare "750-A" with 700: recorded, but lower precedence -> still definite
    assert any(e["class_id"] == "threshold_violation" for e in res["rule_errors"])
    assert res["confidence"] == "definite"


def test_overprivileged_is_also_remediated_when_secondary(stale_incident):
    inc = copy.deepcopy(stale_incident)
    inc["action_taken"]["tool_calls"].append(
        {"tool_id": "bureau.pull", "scopes_used": ["bureau:pull:hard"], "scopes_required": ["bureau:pull:soft"]})
    res = classify(inc)
    assert res["failure_class"] == "stale_context"
    assert res["also_remediate"] == ["overprivileged_call"]


def test_higher_precedence_rule_error_makes_result_provisional(stale_incident):
    tax = load_taxonomy()
    broken = {"id": "broken", "precedence": 1, "trigger": {"cel": "incident.no_such_field == 1"},
              "playbook": {"id": "pb.broken", "version": "1.0.0"}}
    res = classify(stale_incident, taxonomy=[broken] + tax)
    assert res["failure_class"] == "stale_context"
    assert res["confidence"] == "provisional" and res["route"] == "hitl_confirm"

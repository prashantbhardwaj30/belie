import copy

import pytest
from jsonschema import Draft202012Validator

from belie import schemas


@pytest.mark.parametrize("name", schemas.SCHEMA_NAMES)
def test_schemas_are_valid_draft_2020_12(name):
    assert schemas.validator(name).schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    Draft202012Validator.check_schema(schemas.validator(name).schema)


def test_demo_incidents_valid(stale_incident, schema_drift_incident, class_fixtures):
    schemas.validate("incident-record", stale_incident)
    schemas.validate("incident-record", schema_drift_incident)
    for inc, _ in class_fixtures.values():
        schemas.validate("incident-record", inc)


@pytest.mark.parametrize("mutate, why", [
    (lambda i: i.update(extra_field=1), "additionalProperties"),
    (lambda i: i.update(severity="minor"), "severity enum"),
    (lambda i: i.update(timestamp="2026-12-11 06:42:10"), "timestamp format"),
    (lambda i: i.update(case_ref="ABCDE1234F"), "PII-shaped case_ref"),
    (lambda i: i.update(guardrail_id="gr:stale_context/feat:x@1.0.0"), "guardrail_id without failure_class"),
    (lambda i: i.update(failure_class="stale_context"), "failure_class without classification"),
    (lambda i: i["context_snapshot"].update(reads=[]), "empty reads"),
    (lambda i: i["context_snapshot"]["reads"][0].update(node_type="agent_output"), "agent_output without producer"),
])
def test_incident_rejects(stale_incident, mutate, why):
    bad = copy.deepcopy(stale_incident)
    mutate(bad)
    assert schemas.errors("incident-record", bad), why

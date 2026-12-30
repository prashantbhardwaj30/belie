import json
import sys

import pytest

from belie import synth

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1] / "scripts"))
import cleanroom_check as cc  # noqa: E402


def _write(p, obj):
    p.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def test_repo_itself_is_clean_without_denylist():
    assert cc.check([cc.ROOT], None) == []


def test_synthetic_incident_passes_and_tampering_fails(tmp_path):
    inc = synth.incident(1, 3)
    _write(tmp_path / "a.json", inc)
    assert cc.check([tmp_path], None) == []
    inc["action_taken"]["amount_inr"] += 1
    _write(tmp_path / "a.json", inc)
    assert any("not reproducible" in f for f in cc.check([tmp_path], None))


def test_missing_provenance_fails(tmp_path):
    inc = synth.incident(1, 3)
    del inc["provenance"]
    _write(tmp_path / "a.json", inc)
    assert any("provenance" in f for f in cc.check([tmp_path], None))


def test_public_source_requires_source_block(tmp_path):
    inc = synth.incident(1, 3)
    inc["provenance"] = {"origin": "public_source_anonymized", "protocol_version": "1"}
    _write(tmp_path / "a.json", inc)
    assert cc.check([tmp_path], None)
    inc["provenance"]["public_source"] = {"url": "https://example.org/report", "retrieved_on": "2026-12-15",
                                          "terms_note": "CC0", "adaptation_note": "values replaced"}
    _write(tmp_path / "a.json", inc)
    assert cc.check([tmp_path], None) == []


def test_denylist_and_pii(tmp_path):
    (tmp_path / "n.md").write_text("see Project Zebra for details\n", encoding="utf-8")
    assert cc.check([tmp_path], ["project zebra"])
    assert not cc.check([tmp_path], ["something else"])
    (tmp_path / "p.json").write_text(json.dumps({"x": "ABCDE1234F", "y": "a@b.example", "z": "+91 98765 43210"}), encoding="utf-8")
    labels = " ".join(cc.check([tmp_path], None))
    assert "PAN-shaped" in labels and "e-mail" in labels and "+91 phone" in labels


def test_denylist_required_by_default(tmp_path, capsys):
    assert cc.main([str(tmp_path), "--denylist", str(tmp_path / "missing")]) == 2
    assert cc.main([str(tmp_path), "--no-denylist"]) == 0


@pytest.mark.parametrize("value", [
    "bureau.score@1.0.0",
    "applicant.monthly_income@1.0.0",
    "agent.decision_agent.underwriting@0.9.3",
])
def test_versioned_identifiers_are_not_emails(tmp_path, value):
    _write(tmp_path / "generated.json", {"node": value})
    assert cc.check([tmp_path], None) == []


@pytest.mark.parametrize("email", [
    "reviewer@example.org",
    "first.last+tag@mail.example.co.in",
    "reviewer@example.org.",
])
def test_email_beside_versioned_identifier_is_still_flagged(tmp_path, email):
    _write(tmp_path / "mixed.json", {"node": "bureau.score@1.0.0", "contact": email})
    findings = cc.check([tmp_path], None)
    assert len(findings) == 1
    assert "e-mail" in findings[0]
    assert email.rstrip(".") in findings[0]

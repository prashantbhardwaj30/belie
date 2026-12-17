import replay


def test_replay_runs_end_to_end(capsys):
    assert replay.main(write_generated=False) == 0
    out = capsys.readouterr().out
    assert "BEFORE (no guardrail): verdict=approve income_used=80000" in out
    assert "route=refresh_and_requeue" in out
    assert "verdict=refer income_used=60000" in out
    assert "CANNOT_EVALUATE ['NULL_INPUT']" in out
    assert "decision=PROMOTE" in out

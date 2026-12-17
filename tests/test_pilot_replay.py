import json
import sys
from pathlib import Path

from belie import synth

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_pilot_replay as rp  # noqa: E402


def test_dry_run_on_synthetic_data(tmp_path):
    data = tmp_path / "d"
    synth.generate(20261215, 24, 120, data)
    result, code = rp.run(data, tmp_path / "o")
    assert result["n_replay_episodes"] == 23 and result["misclassified_replay_episodes"] == 0
    assert result["M1"]["decision"] in {"PASS", "PASS_SUPPORTED"} and result["M1"]["detected"] == 23
    assert result["M3"]["k"] == 0 and result["M3"]["n"] == 120 and result["M3"]["decision"] == "PASS_SUPPORTED"
    assert result["M2"]["decision"] == "NOT_MEASURED" and result["overall"] == "INCOMPLETE" and code == 1
    assert (tmp_path / "o" / "results.md").read_text(encoding="utf-8").count("|") > 20


def test_with_reviewer_times(tmp_path):
    data = tmp_path / "d"
    synth.generate(20261215, 24, 120, data)
    rt = {e["incident_id"]: {"review_seconds": 600, "verify_seconds": 60}
          for e in json.loads((data / "baseline_timing.json").read_text(encoding="utf-8"))["episodes"]}
    result, code = rp.run(data, tmp_path / "o", reviewer_times=rt)
    assert result["M2"]["decision"] in {"PASS", "PASS_SUPPORTED"} and code == 0 and result["overall"] == "PASS"


def test_freeze_check_detects_tampering(tmp_path):
    data = tmp_path / "d"
    synth.generate(20261215, 24, 120, data)
    f = next((data / "incidents").glob("*.json"))
    f.write_text(f.read_text(encoding="utf-8").replace("1", "2", 1), encoding="utf-8")
    result, code = rp.run(data, tmp_path / "o")
    assert code == 2 and result["error"] == "freeze check failed"


def test_too_few_episodes_cannot_pass(tmp_path):
    data = tmp_path / "d"
    synth.generate(20261215, 12, 120, data)
    result, code = rp.run(data, tmp_path / "o")
    assert result["M1"]["decision"] == "FAIL" and code == 1


def test_too_few_known_good_cannot_pass(tmp_path):
    data = tmp_path / "d"
    synth.generate(20261215, 24, 99, data)
    result, code = rp.run(data, tmp_path / "o")
    assert result["M3"]["decision"] == "FAIL"

import hashlib
import sys
from pathlib import Path

from belie import ROOT, synth

sys.path.insert(0, str(ROOT / "scripts"))
import run_pilot_replay as rp  # noqa: E402


def _tree_hash(d: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(d.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(d)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def test_g1_harness_does_not_modify_its_inputs(tmp_path):
    data = tmp_path / "d"
    synth.generate(20261215, 24, 100, data)
    before = _tree_hash(data)
    rp.run(data, tmp_path / "out")
    assert _tree_hash(data) == before


def test_g3_verdict_path_never_reads_cached_verified_fallback():
    paths = [ROOT / "belie" / "guardrail.py", ROOT / "belie" / "classify.py", ROOT / "belie" / "cel.py"]
    paths += sorted((ROOT / "belie" / "forge").glob("*.py"))
    paths += [ROOT / "scripts" / "run_pilot_replay.py"]
    offenders = [str(p) for p in paths if "last_verified" in p.read_text(encoding="utf-8")]
    assert offenders == []

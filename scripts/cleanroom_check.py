"""Pre-commit review gate for docs/clean-room-protocol.md, section 6. Stdlib plus this repo's own package.

    python scripts/cleanroom_check.py [--denylist FILE] [PATH ...]

Checks (any finding -> exit code 1):
  1. Denylist: no line of any text file matches a term in the contributor's PRIVATE denylist file
     (default ./.cleanroom-denylist, git-ignored, never committed). One term per line, '#' comments.
     The script refuses to run without a denylist unless --no-denylist is given (CI does that and relies
     on checks 2-4 only; the denylist check is a local, per-contributor control).
  2. Every incident-shaped JSON file validates against schemas/incident-record.schema.json,
     including the required provenance block.
  3. origin=synthetic_generated records are re-generated from (seed, index) and must match byte for byte.
  4. PII-shaped strings (PAN, Aadhaar-like 12 digits, e-mail addresses, +91 phone numbers) in JSON files.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from belie import schemas, synth  # noqa: E402

SKIP_DIRS = {".git", ".venv", "__pycache__", ".pytest_cache", "node_modules", "synthetic_data"}
TEXT_SUFFIXES = {".md", ".py", ".json", ".yaml", ".yml", ".toml", ".txt", ".cfg", ".ini", ".csv"}
PII = {
    "PAN-shaped": re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b"),
    "Aadhaar-shaped": re.compile(r"(?<![\w-])[2-9][0-9]{3}[ -]?[0-9]{4}[ -]?[0-9]{4}(?![\w-])"),
    "e-mail": re.compile(r"[\w.+-]+@(?:[\w-]+\.)+[^\W\d_]{2,}(?![\w-])"),
    "+91 phone": re.compile(r"\+91[ -]?[0-9]{5}[ -]?[0-9]{5}"),
}


def iter_files(paths: list[Path]):
    for base in paths:
        if base.is_file():
            yield base
            continue
        for p in sorted(base.rglob("*")):
            if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES and not (SKIP_DIRS & set(p.relative_to(base).parts)):
                yield p


def load_denylist(path: Path) -> list[str]:
    return [ln.strip().lower() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def check(paths: list[Path], denylist: list[str] | None) -> list[str]:
    findings: list[str] = []
    for p in iter_files(paths):
        try:
            text = p.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append(f"{p}: not valid UTF-8 text; remove or convert it")
            continue
        if p.resolve().name == ".cleanroom-denylist":
            findings.append(f"{p}: the denylist must never be committed")
            continue
        if denylist:
            for n, line in enumerate(text.splitlines(), 1):
                low = line.lower()
                for term in denylist:
                    if term in low:
                        findings.append(f"{p}:{n}: matches a denylist term (term number {denylist.index(term) + 1})")
        if p.suffix.lower() != ".json":
            continue
        for label, rx in PII.items():
            for m in rx.finditer(text):
                findings.append(f"{p}: {label} string {m.group(0)!r}")
        try:
            obj = json.loads(text)
        except json.JSONDecodeError as exc:
            findings.append(f"{p}: invalid JSON ({exc.msg})")
            continue
        if isinstance(obj, dict) and "incident_id" in obj and "context_snapshot" in obj:
            errs = schemas.errors("incident-record", obj)
            findings += [f"{p}: schema: {e}" for e in errs[:5]]
            prov = obj.get("provenance", {})
            if not errs and prov.get("origin") == "synthetic_generated":
                g = prov["generator"]
                if g["script"] != synth.SCRIPT or g["generator_version"] != synth.GENERATOR_VERSION:
                    findings.append(f"{p}: generator script/version differs from this repo; regenerate")
                elif synth.incident(g["seed"], g["index"]) != obj:
                    findings.append(f"{p}: not reproducible from seed={g['seed']} index={g['index']}")
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*", type=Path, default=[ROOT])
    ap.add_argument("--denylist", type=Path, default=ROOT / ".cleanroom-denylist")
    ap.add_argument("--no-denylist", action="store_true", help="skip check 1 (CI only)")
    a = ap.parse_args(argv)
    deny = None
    if not a.no_denylist:
        if not a.denylist.is_file():
            print(f"error: denylist {a.denylist} not found. Create it (see docs/clean-room-protocol.md, section 6) "
                  "or pass --no-denylist in CI.", file=sys.stderr)
            return 2
        deny = load_denylist(a.denylist)
        if not deny:
            print("error: denylist is empty; add at least your employer's names and internal project names.", file=sys.stderr)
            return 2
    findings = check(a.paths, deny)
    for f in findings:
        print(f)
    print(f"cleanroom_check: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())

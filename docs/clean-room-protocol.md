# Clean-room protocol

Version 1 (`provenance.protocol_version = "1"`), 15 Dec 2026 (IST). Applies to every file in this repository and to every contribution.

This protocol is a set of checkable rules. It reduces the risk of leaking non-public information. It does not prove the absence of a leak, and it is not legal advice (section 9).

## 1. The rule

**No data, text, code, names, thresholds, field names, ticket content or traces that come from any contributor's employer or client, or from any other non-public source, may enter this repository.** Only the two sources in section 2 are allowed. There is no "sanitised internal data" category: if an incident started inside an organisation, it is not usable here, however thoroughly it is edited.

Also excluded: knowledge of internal system names, internal data dictionaries, internal policy values and internal incident narratives, even when typed from memory without copying a file. If a detail is only known to you because of your job, leave it out.

## 2. Allowed origins

`provenance.origin` in schemas/incident-record.schema.json has exactly three values. Nothing else validates.

| `origin` | Meaning | Required extra fields |
|---|---|---|
| `synthetic_generated` | Produced by belie/synth.py from a seed | `generator`: script, generator_version, seed, index |
| `synthetic_handwritten` | Invented by hand (the two demo incidents) | none |
| `public_source_anonymized` | Adapted from a public document (regulator order, published post-mortem, paper) | `public_source`: url (https), retrieved_on, terms_note, adaptation_note |

## 3. Synthetic incidents: generation method

Script: **belie/synth.py** (tests: tests/test_synth.py). Run from the repo root:

```
python -m belie.synth --seed 20261215 --incidents 24 --known-good 120 --out synthetic_data/seed-20261215
```

Method, as implemented:

1. **Template.** Every incident is a deep copy of demo/schema_drift/incident.json (itself `synthetic_handwritten`) with fields overwritten by the generator. The generator adds no content that is not derived from the template, the seed or the constants in synth.py.
2. **Seeded and reproducible.** Every varying value is `sha256(seed:labels)`, never a global RNG, the wall clock, the machine or the environment. The base time is the constant `EPOCH` (2026-01-05T04:00:00Z). The same `(seed, GENERATOR_VERSION)` gives byte-identical files; tests/test_synth.py checks it, and `manifest.json` records the sha256 of every output file.
3. **What varies.** Drift kind (four: suffix letter such as `750-A`, numeric string, decimal number, padded string), score (300 to 900, an illustrative range, not a claim about any bureau), income, existing obligations, amounts, mapping version, timestamps, record versions, `case_ref` (sha256-derived, pseudonymous format), trace id.
4. **Identifiers.** Synthetic incident ids use sequence numbers 9000 and up (`INC-<date>-9nnn`); synthetic decision ids use `DEC-<date>-9nnnnnn` (incidents) and `DEC-<date>-8nnnnnn` (known-good). This is a convention to make them visibly artificial. It is not enforced by the schema.
5. **Baseline timing is invented.** `baseline_timing.json` draws time-to-acknowledge uniformly from 6 to 72 h and resolution as acknowledge plus 12 to 96 h. These are assumptions to exercise the harness. The file says so in `assumptions`. They must never be described as observed.
6. **Changing the generator.** Any change that alters output bumps `GENERATOR_VERSION`. scripts/cleanroom_check.py rejects `synthetic_generated` records whose script or version differs from the repo, or that cannot be re-generated from their `(seed, index)`.

Generated data is not committed by default (`synthetic_data/` is git-ignored). Commit it only with its `manifest.json`.

## 4. Public-source incidents: anonymisation rules

Use only when a synthetic incident cannot express the point. Each rule is checkable by a reviewer reading the diff.

1. **Source is public and citable.** An https URL a stranger can open without login. Record `retrieved_on` (YYYY-MM-DD, IST date) and, in `terms_note`, the licence or terms that allow reuse. If the terms are unclear, do not use it.
2. **Facts, not text.** Describe the failure mechanism in your own words. Do not copy paragraphs, tables or figures.
3. **Remove every identifier.** No names of people, organisations, products, systems, branches, locations smaller than a country, account or case numbers, tickets, URLs, e-mail addresses, phone numbers. `case_ref` is regenerated (`case_` + 16 hex digits from sha256 of a fresh random label).
4. **Replace values.** Monetary amounts, scores, rates, counts and thresholds are replaced by invented values of the same type and plausible magnitude. Keep a value only if it is itself part of the public source's headline fact.
5. **Shift time.** Replace all timestamps with invented UTC timestamps, preserving intervals only where the interval is the point.
6. **No re-identification path.** A reader who knows the public source must not learn anything from the record beyond what the source already states.
7. **Say what you changed.** `adaptation_note` lists the identifiers removed, values replaced and timestamps shifted, in one or two sentences.
8. **Two-person check.** A second maintainer, who has not read the source before, reads the record and the `adaptation_note`, and confirms they cannot tell which organisation it came from beyond the cited source.

## 5. Provenance field

Every incident record carries a required `provenance` object (schemas/incident-record.schema.json, `$defs/provenance`; `additionalProperties: false`; conditional `if/then` ties each origin to its required block). Tests: tests/test_schemas.py (demo incidents), tests/test_cleanroom_check.py (missing and malformed provenance fail).

```json
"provenance": {"origin": "synthetic_generated", "protocol_version": "1",
  "generator": {"script": "belie/synth.py", "generator_version": "1.0.0", "seed": 20261215, "index": 7}}
```

```json
"provenance": {"origin": "public_source_anonymized", "protocol_version": "1",
  "public_source": {"url": "https://example.org/published-postmortem", "retrieved_on": "2026-12-15",
                    "terms_note": "<licence or terms>", "adaptation_note": "<identifiers removed, values replaced, timestamps shifted>"}}
```

The known-good corpus file carries the same block at corpus level. **Schema version note:** `provenance` is added as a required field without bumping `schema_version` (still `1.0.0`), because this public copy has no earlier released records. A real deployment that already stores 1.0.0 records must bump the version and migrate.

## 6. Review gate before commit

Every commit that adds or changes data, docs or code passes all of the following. Nothing is merged on a failing gate.

1. **Private denylist.** Create `.cleanroom-denylist` in the repo root (git-ignored; **never commit it**, and never paste its terms into the repo, issues or PR text). One term per line, `#` comments. Include: your employer's and clients' names and abbreviations, their product and internal project names, internal system and team names, internal domain names, and any distinctive field names or codes you know from work. The terms are matched case-insensitively against every line of every text file.
2. **Run the checker:** `python scripts/cleanroom_check.py` (scripts/cleanroom_check.py). It fails (exit 1) on: a denylist match; an incident-shaped JSON file that does not validate, including missing `provenance`; a `synthetic_generated` record that does not regenerate byte-identically from its `(seed, index)`; PAN-, Aadhaar-, e-mail- or +91-phone-shaped strings in JSON files. It refuses to run without a denylist (exit 2). The provided workflow (`.github/workflows/ci.yml`, not executed in the environment that produced this repo) runs it with `--no-denylist` (the denylist is per contributor and private), so CI covers the schema, reproducibility and PII-shape checks only. **CI passing therefore does not mean the denylist check was done.**
3. **Run the tests:** `python -m pytest -q`.
4. **Pre-commit hook (optional but recommended).** Save as `.git/hooks/pre-commit` and make it executable:
   ```
   #!/bin/sh
   python scripts/cleanroom_check.py || exit 1
   python -m pytest -q || exit 1
   ```
5. **Second-person review** of every new or changed incident record, doc paragraph and code comment, using the attestation checklist (section 7) as the review list. The reviewer must not be the author.
6. **Pull request template** (`.github/PULL_REQUEST_TEMPLATE.md`) repeats the checklist. A PR without all boxes ticked is not merged.

Limits of the gate: the denylist only catches terms you thought of; it cannot catch a paraphrase, a distinctive number, or a plausible-looking structure that is in fact internal. That is why section 1 also bans details known only through work, and why a second person reviews.

## 7. Contributor attestation checklist

Copy into the PR description. Tick every item or do not submit.

```markdown
Clean-room attestation (docs/clean-room-protocol.md, protocol version 1)
- [ ] I wrote this contribution on my own time and on a device I own, or I hold written permission from my employer that covers it.
- [ ] It contains no data, text, code, names, field names, thresholds, ticket content or traces from my employer, a client, or any non-public source.
- [ ] I did not type in details that I know only because of my job, even from memory.
- [ ] Every incident record has `provenance`, with origin one of: synthetic_generated, synthetic_handwritten, public_source_anonymized.
- [ ] Every synthetic_generated record regenerates from its seed and index (`scripts/cleanroom_check.py` passes).
- [ ] Every public_source_anonymized record has a public https URL, retrieval date, terms note and adaptation note, and follows section 4.
- [ ] I ran `scripts/cleanroom_check.py` with my private denylist; it reported 0 findings.
- [ ] I ran `python -m pytest -q`; it passes.
- [ ] No personal data (names, PAN, Aadhaar, phone, e-mail, account numbers) appears anywhere.
- [ ] A second person, not the author, has reviewed the diff against this list: <reviewer handle>
- [ ] I will follow section 8 immediately if I find a problem later.
```

## 8. If a leak is found

Applies to anyone, at any time, including after release. Do these in order.

1. **Stop** adding to the affected area. Do not discuss the content in public issues, PRs or chat.
2. **Report privately** to the repository maintainers (use the security contact once one exists: *TODO: set a private reporting address; none is defined in this repo*). Say which file, which commit, and who you believe the information belongs to. Do not paste the leaked content in the report.
3. **Contributor's own employer or client data:** the contributor tells their employer's designated contact and, where applicable, their own counsel, promptly. Do not wait for the repository process.
4. **Remove from the default branch** the same day: revert or delete the content, then **rewrite history** to remove it from all commits, tags and release assets (for example with `git filter-repo`; confirm the exact procedure with the maintainers). A plain revert leaves the content in history and is not sufficient.
5. **Invalidate copies:** delete forks and releases you control; ask hosting support to purge cached views and dangling commits if the leak was public; delete published packages and the zip assets containing it; rotate any credentials involved.
6. **Record** in `docs/leak-log.md` (create it on first use): date (IST), what class of information (not the content), commits affected, actions taken, who was told. No leaked content in the log.
7. **Re-run** `scripts/cleanroom_check.py` on the whole repo and re-verify every dataset manifest hash. Add the missing term or check to the denylist or the checker so the same slip fails next time.
8. **Review the process:** the second reviewer from the original PR and the author write down what the checklist missed. Update this protocol (bump the version) if a rule was missing.
9. **Pilot data:** if the leak touched pilot inputs, kill criterion K2 in docs/pilot-runbook.md applies. Pilot results that used the affected data are withdrawn.

## 9. What this protocol does not do

- It does not make a contribution legally safe. Employment contracts, IP-assignment and confidentiality terms differ. Each contributor must check theirs, in writing, before the first public commit. This is the contributor's responsibility, not the repo's.
- It does not detect paraphrased or inferred internal information.
- It does not cover third-party licences for code dependencies; check those separately.
- `protocol_version` records which version a contributor attested to. It is not a certification.

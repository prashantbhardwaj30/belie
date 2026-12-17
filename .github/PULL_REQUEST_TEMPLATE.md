## What changed

<one or two sentences>

## Clean-room attestation (docs/clean-room-protocol.md, protocol version 1)
- [ ] I wrote this contribution on my own time and on a device I own, or I hold written permission from my employer that covers it.
- [ ] It contains no data, text, code, names, field names, thresholds, ticket content or traces from my employer, a client, or any non-public source.
- [ ] I did not type in details that I know only because of my job, even from memory.
- [ ] Every incident record has `provenance` with origin synthetic_generated, synthetic_handwritten or public_source_anonymized.
- [ ] Every synthetic_generated record regenerates from its seed and index.
- [ ] Every public_source_anonymized record has a public https URL, retrieval date, terms note and adaptation note.
- [ ] I ran `python scripts/cleanroom_check.py` with my private denylist: 0 findings.
- [ ] I ran `python -m pytest -q`: passes.
- [ ] No personal data appears anywhere.
- [ ] A second person, not the author, reviewed this diff against this list: @<handle>

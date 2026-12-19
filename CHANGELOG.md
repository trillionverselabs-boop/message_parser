# Changelog

## v0.1.0 — 2026-12-19

Initial standalone prototype.

### Added
- Offline deterministic extractor: dates, budgets (including `k`/`million`), channels, regions,
  owners, campaign names, personal-data detection, and a completeness-based confidence score.
  Runs with no API key and no LLM.
- Deterministic rule engine: confidence floor, required fields, compliance escalation keywords,
  blocked claim terms, GDPR/consent markers for EMEA/GLOBAL + personal data, budget cap, and
  channel-to-SLA routing.
- Eval suite: 8 realistic cases across `APPROVED`, `FLAGGED`, and `ESCALATED`; offline full-pipeline,
  fixture-only, and live Nous modes. `--json` emits machine-readable results.
- Nous Portal live extraction using free models with fallback, markdown-fence stripping, schema
  normalisation, and confidence clamping.
- Generated static page for `work1.trillionverselabs.com`, built from the real eval output.

### Edge cases caught and patched
- `5,000 CISOs` must not be read as a budget. Budget parsing requires a `$` or an explicit
  "budget" context; a bare comma-separated count is ignored.
- "maybe web or email" must not guess a channel. Ambiguous multi-channel input yields `null`
  and is handled by the required-field gate.
- Vague requests must not invent a campaign name. The parser returns `null` and drops confidence
  below the auto-approve floor, producing `ESCALATED` rather than a plausible-looking approval.
- Owner labels are case-insensitive (`Owner:` and `owner:` both parse).
- LLM output may arrive fenced in markdown; fences are stripped before JSON parsing. Missing or
  malformed fields are normalised, and confidence is clamped to 0–1.
- A disappearing or failing Nous model must not block the gate: the free-model list falls through
  to the next free model, and offline mode needs no key at all.

### Planned
- Live Nous extraction against real messy inputs and a failure-first eval pass.
- Audit log of every verdict with the exact rule that fired.
- SLA calendar/timezone handling and owner-team routing beyond the static map.

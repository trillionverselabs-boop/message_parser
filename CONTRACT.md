# CONTRACT — gtm-intake-gate prototype

## The decision
Can a messy campaign request be auto-approved, sent to human QA, or escalated — decided by
deterministic code on top of extraction, with the LLM never grading its own approval?

## The shape
- One call in, one verdict out: `APPROVED`, `FLAGGED`, or `ESCALATED`, plus SLA team, SLA hours,
  and the reasons that produced the verdict.
- Required fields: `campaign_name`, `channel`, `region`, `launch_date`, `owner`. Budget is not
  required (its absence is not a flag); over-cap budget is.
- Escalate: confidence < 0.70, compliance keyword, EMEA/GLOBAL + personal data without a
  consent/GDPR marker, or budget > $25,000.
- Flag: blocked claim term, or any missing required field.
- 8 eval cases in `evals/`; the deployed page shows 7 rule paths (TC-01 and TC-05 share the
  clean path) and states the full count on the page. Full per-case output: `evals/last_run.json`.
- Offline default: no API key, no LLM. `--live` uses Nous Portal free models only.

## The depth
- Offline parser: deterministic heuristics, returns the same schema and a confidence score.
- Live parser: Nous Portal chat completions, JSON-only prompt, fences stripped, schema
  normalised, confidence clamped 0–1. Free-model list with fallback; no paid model.
- Gate: ordered checks (confidence, required fields, compliance keywords, blocked claims,
  GDPR/PII, budget cap), verdict precedence ESCALATED > FLAGGED > APPROVED.
- Page: one page, 7 enumerated rule-path rows, 8/8 score stated, backup path named.

## The sample
`evals/last_run.json` from the real `python evals/run_eval.py` run: 8/8 PASS, score 100%,
offline mode, no API key. The page is generated from that file, not hand-copied.

## The kill line
If the offline suite does not reach 8/8 with no API key, or the deployed URL does not serve the
built page with a 200 and the stated title, the prototype is not done — fix or stop, do not
describe it as working.

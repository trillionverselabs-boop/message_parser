# GTM Intake & Policy Guardrail Gate

A standalone prototype that turns messy campaign requests (Slack, email, rough briefs) into structured
JSON, applies **deterministic policy/SLA/compliance checks in code**, and routes every request to
`APPROVED`, `FLAGGED`, or `ESCALATED`.

**Live prototype:** https://work1.trillionverselabs.com/

![GTM Intake Gate architecture](images/architecture.png)

**Repository:** `message_parser` (public) · the intake gate parses messy messages into structured briefs.

**Try it:** open the live URL, paste a message (or pick an example), and press **Run gate**. No API key is needed — the browser runs the same rules. Default test message:

> hey can we kick off a Q1 enterprise webinar? channel webinar, region NA, launch 2027-02-15, budget $8,000, owner Maya Lin, target security VPs. using a purchased list of 5,000 CISOs.

Expected: **ESCALATED** — `Compliance trigger detected: 'purchased list'`.

Clean request → `APPROVED`; missing date/owner → `FLAGGED`; vague request → `ESCALATED` (low confidence).

## Why this exists

Campaign ops bottlenecks happen at the front door: incomplete requests, missing owners, unvetted claims,
and compliance surprises arriving right before launch. Most "AI intake" demos stop at summarizing the text.
This one separates **LLM/extraction** from **code-level governance**: the model (or a deterministic parser)
structures the request; Python enforces every rule. The LLM never decides `APPROVED` or `ESCALATED`.

## How it works

```text
Raw request (Slack / Email / Brief)
        │
        ▼
Extraction ── Nous Portal free model (optional)  OR  built-in offline parser
        │
        ▼
rules.yaml gate ── required fields, confidence floor, compliance keywords, blocked claims,
                  GDPR/PII by region, budget cap, SLA routing
        │
        ├── APPROVED   -> owner team + SLA hours
        ├── FLAGGED    -> missing info / blocked copy -> human QA
        └── ESCALATED  -> compliance risk / high budget / low confidence -> human + legal/secops
```

## Quickstart

```bash
pip install pyyaml

# Full offline eval: 8 cases, no API key, no LLM. Exits 0 only at 8/8.
python evals/run_eval.py

# Single request, offline parser
python intake_gate.py "Launch Q1 Enterprise Webinar on 2027-02-15. Channel: webinar. Region: NA. Budget $8,000. Owner: Maya Lin."

# Rule-engine-only check against known extractions
python evals/run_eval.py --fixtures
```

Live extraction uses Nous Portal (`https://inference-api.nousresearch.com/v1`) and **free models only**:

```bash
export NOUS_API_KEY="your-nous-portal-key"
python evals/run_eval.py --live
python intake_gate.py --live "..."
```

`NOUS_MODEL` and `NOUS_BASE_URL` are optional overrides. The default model list tries
`qwen/qwen4-max:free`, `tencent/hy4-flash:free`, then `upstage/solar-mini4:free` and falls through if a
model disappears or errors. No paid model is used.

## Files

| File | Purpose |
| :--- | :--- |
| `intake_gate.py` | Offline extractor, optional Nous Portal call, and the deterministic rule engine |
| `rules.yaml` | SLAs, required fields, thresholds, compliance terms, channel routing |
| `evals/run_eval.py` | 8-case suite: offline full pipeline, `--fixtures` rule-only, `--live` Nous |
| `README.md` | This file |
| `CHANGELOG.md` | v0.1.0 and the edge cases patched |
| `site/index.html` | Interactive demo at `work1.trillionverselabs.com/`: paste a message → verdict + reasons |
| `site/instruct.html` | `/instruct` — architecture, run instructions, examples |
| `site/gate.js` | Browser runtime that mirrors the Python rules (8/8 parity) |
| `site/last_run.json` | Latest eval output (all 8 cases) |
| `tools/test_gate_js.cjs` | `node tools/test_gate_js.cjs` — asserts browser/Python parity |
| `workers/work1.js` | Cloudflare Worker that serves the app behind Cloudflare Access |
| `tools/make_images.py` | Regenerates the architecture and social-preview images |
| `images/architecture.png` | Pipeline explainer used in this README |
| `images/social-preview.png` | 1200x630 repo social preview |

## Design decisions

- **Offline by default.** `python evals/run_eval.py` needs no key and no model; it exercises the real
  parser and the real gate. `--live` is opt-in.
- **No self-grading.** Extraction output is data. `evaluate_rules` is pure Python over `rules.yaml`.
- **Policy as config.** Ops can change SLAs, caps, keywords, and routing without touching code or prompts.
- **Free models only.** Live extraction falls back across free Nous models; a missing model is not a
  hard failure if another free model answers.
- **Deterministic verdicts.** Escalation outranks flagging; flagging outranks approval. Every verdict
  carries the reasons that produced it.
- **Browser mirror of the rules.** `site/gate.js` reproduces the Python extraction and rule logic, and
  `node tools/test_gate_js.cjs` asserts 8/8 parity so the live demo and the CLI cannot drift.

## Eval result

`python evals/run_eval.py` → **8/8 passed (100%)**, offline, no API key.
The deployed page shows 7 rule paths because TC-01 and TC-05 share the clean path; `last_run.json`
carries all 8 cases.

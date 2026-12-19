#!/usr/bin/env python3
"""Build the work1.trillionverselabs.com prototype page from the real eval output.

Reads evals/last_run.json (produced by `python evals/run_eval.py --json ...`)
and writes site/index.html. The page is generated, never hand-edited.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "evals" / "last_run.json"
OUT = ROOT / "site" / "index.html"

# Seven rule paths. TC-01 and TC-05 share the clean path, so eight cases
# map to seven enumerated rows on the page.
PATHS = [
    {
        "id": "clean",
        "title": "Clean, complete request",
        "short": "All required fields present; no compliance trigger; budget under cap.",
        "cases": ["TC-01", "TC-05"],
        "primary": "TC-01",
        "note": "TC-05 (EMEA + explicit GDPR opt-in) also APPROVED via this same path.",
    },
    {
        "id": "missing",
        "title": "Missing required fields",
        "short": "launch_date or owner absent -> human QA before launch.",
        "cases": ["TC-02"],
        "primary": "TC-02",
        "note": "",
    },
    {
        "id": "purchased",
        "title": "Purchased / scraped list",
        "short": "Compliance keyword -> legal + secops sign-off.",
        "cases": ["TC-03"],
        "primary": "TC-03",
        "note": "",
    },
    {
        "id": "emea-pii",
        "title": "EMEA/GLOBAL PII without consent",
        "short": "Personal data in a regulated region with no GDPR/opt-in marker.",
        "cases": ["TC-04"],
        "primary": "TC-04",
        "note": "",
    },
    {
        "id": "claim",
        "title": "Blocked claim term",
        "short": "Copy/brand QA before launch.",
        "cases": ["TC-06"],
        "primary": "TC-06",
        "note": "",
    },
    {
        "id": "budget",
        "title": "Budget over auto-approve cap",
        "short": "Above $25,000 -> approval gate.",
        "cases": ["TC-07"],
        "primary": "TC-07",
        "note": "",
    },
    {
        "id": "vague",
        "title": "Vague / low-confidence request",
        "short": "Confidence < 0.70 -> clarify or escalate.",
        "cases": ["TC-08"],
        "primary": "TC-08",
        "note": "",
    },
]


def esc(value: object) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def verdict_class(verdict: str) -> str:
    return {"APPROVED": "ok", "FLAGGED": "warn", "ESCALATED": "bad"}.get(verdict, "")


def main() -> int:
    if not RESULTS.exists():
        print(f"Missing {RESULTS}. Run: python evals/run_eval.py --json evals/last_run.json", file=sys.stderr)
        return 1

    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    cases = {case["id"]: case for case in data["cases"]}
    if data["passed"] != data["total"]:
        print(f"Refusing to build: eval score is {data['passed']}/{data['total']}, not 8/8.", file=sys.stderr)
        return 1

    rows = []
    for path in PATHS:
        case = cases.get(path["primary"])
        if case is None:
            print(f"Missing {path['primary']} in results", file=sys.stderr)
            return 1
        rows.append(
            f"<tr class='path-row' data-path='{path['id']}'>"
            f"<td><button class='path-link' type='button'>{esc(path['title'])}</button></td>"
            f"<td><span class='badge {verdict_class(case['actual'])}'>{esc(case['actual'])}</span></td>"
            f"<td>{esc(path['short'])}</td>"
            f"<td class='mono'>{esc(' / '.join(path['cases']))}</td>"
            f"</tr>"
        )
    rows_html = "\n".join(rows)

    payload = {
        "paths": [
            {
                "id": path["id"],
                "title": path["title"],
                "short": path["short"],
                "cases": path["cases"],
                "primary": path["primary"],
                "note": path["note"],
            }
            for path in PATHS
        ],
        "cases": cases,
        "summary": {
            "total": data["total"],
            "passed": data["passed"],
            "score_percent": data["score_percent"],
            "mode": data["mode"],
        },
    }
    data_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)

    html = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GTM Intake &amp; Policy Guardrail Gate — TVL Prototype</title>
<meta name="description" content="A standalone prototype that turns messy campaign requests into structured briefs and deterministic APPROVED / FLAGGED / ESCALATED verdicts with SLA routing. Runs offline with no LLM.">
<style>
  :root {
    --bg: #070a12;
    --panel: #0f1524;
    --panel-2: #111827;
    --line: #1f2937;
    --fg: #e5e7eb;
    --muted: #94a3b8;
    --cyan: #22d3ee;
    --violet: #8b5cf6;
    --green: #34d399;
    --amber: #fbbf24;
    --red: #f87171;
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; }
  body {
    background: var(--bg);
    color: var(--fg);
    font: 16px/1.55 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  a { color: var(--cyan); }
  .wrap { max-width: 1060px; margin: 0 auto; padding: 0 22px; }
  header.top {
    border-bottom: 1px solid var(--line);
    background: rgba(7,10,18,.92);
    position: sticky; top: 0; z-index: 10;
    backdrop-filter: blur(8px);
  }
  .top-inner {
    max-width: 1060px; margin: 0 auto; padding: 14px 22px;
    display: flex; align-items: center; gap: 14px; flex-wrap: wrap;
  }
  .mark {
    font: 700 12px/1 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    letter-spacing: .16em; color: var(--cyan); text-transform: uppercase;
  }
  .top-inner .sep { color: var(--line); }
  .top-inner .title { color: var(--muted); font-size: 14px; }
  .pill {
    margin-left: auto;
    font: 600 11px/1 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    letter-spacing: .12em; text-transform: uppercase;
    color: var(--green); border: 1px solid rgba(52,211,153,.35);
    background: rgba(52,211,153,.08);
    padding: 7px 10px; border-radius: 999px;
  }
  main { padding: 46px 0 64px; }
  .kicker {
    font: 600 11px/1 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    letter-spacing: .18em; text-transform: uppercase; color: var(--violet);
  }
  h1 {
    font-size: clamp(34px, 5.4vw, 58px);
    line-height: 1.04; letter-spacing: -.02em;
    margin: 16px 0 16px; max-width: 900px;
  }
  .lede {
    font-size: clamp(17px, 2.1vw, 21px); color: #cbd5e1;
    max-width: 820px; margin: 0 0 24px;
  }
  .stats { display: flex; gap: 10px; flex-wrap: wrap; margin: 0 0 8px; }
  .stat {
    border: 1px solid var(--line); background: var(--panel);
    padding: 10px 13px; border-radius: 10px;
    font: 600 12px/1.2 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    color: #cbd5e1;
  }
  .stat b { color: var(--cyan); }
  section { margin-top: 46px; }
  h2 {
    font-size: clamp(22px, 3vw, 30px); letter-spacing: -.01em;
    margin: 0 0 8px;
  }
  .section-head { max-width: 820px; margin-bottom: 18px; }
  .section-head p { color: var(--muted); margin: 0; }
  .flow {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px;
    margin: 18px 0 0;
  }
  .node {
    border: 1px solid var(--line); background: linear-gradient(180deg, var(--panel-2), var(--panel));
    border-radius: 12px; padding: 14px 14px 12px;
  }
  .node .n {
    font: 700 10px/1 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    color: var(--cyan); letter-spacing: .14em;
  }
  .node .t { margin-top: 8px; font-weight: 650; font-size: 15px; }
  .node .d { color: var(--muted); font-size: 13px; margin-top: 4px; }
  .arrow {
    grid-column: 1 / -1; text-align: center; color: var(--violet);
    font: 700 16px/1 ui-monospace, monospace; margin: -2px 0;
  }
  table.paths {
    width: 100%; border-collapse: collapse; background: var(--panel);
    border: 1px solid var(--line); border-radius: 14px; overflow: hidden;
  }
  table.paths th {
    text-align: left; font: 600 11px/1.3 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    letter-spacing: .12em; text-transform: uppercase; color: var(--muted);
    padding: 12px 14px; background: #0b1120; border-bottom: 1px solid var(--line);
  }
  table.paths td {
    padding: 13px 14px; border-bottom: 1px solid rgba(31,41,55,.8);
    vertical-align: top; font-size: 14.5px;
  }
  table.paths tr:last-child td { border-bottom: 0; }
  table.paths tr.path-row { cursor: pointer; transition: background .12s ease; }
  table.paths tr.path-row:hover { background: rgba(34,211,238,.045); }
  table.paths tr.path-row.active { background: rgba(34,211,238,.08); }
  .path-link {
    all: unset; cursor: pointer; color: var(--fg); font-weight: 650; font-size: 14.5px;
  }
  .path-link:hover { color: var(--cyan); }
  .mono { font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 12.5px; color: #a9b4c7; }
  .badge {
    display: inline-block; padding: 4px 8px; border-radius: 999px;
    font: 700 11px/1 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    letter-spacing: .08em; white-space: nowrap;
  }
  .badge.ok { color: var(--green); background: rgba(52,211,153,.1); border: 1px solid rgba(52,211,153,.35); }
  .badge.warn { color: var(--amber); background: rgba(251,191,36,.1); border: 1px solid rgba(251,191,36,.35); }
  .badge.bad { color: var(--red); background: rgba(248,113,113,.1); border: 1px solid rgba(248,113,113,.35); }
  .result {
    margin-top: 14px; border: 1px solid var(--line); border-radius: 14px;
    background: linear-gradient(180deg, var(--panel-2), var(--panel));
    padding: 18px 18px 16px;
  }
  .result[hidden] { display: none; }
  .result-top { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; }
  .result-title { font-size: 18px; font-weight: 700; }
  .result-sub { color: var(--muted); font-size: 14px; }
  .grid {
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 14px 0 0;
  }
  .field {
    border: 1px solid rgba(31,41,55,.9); background: rgba(7,10,18,.45);
    border-radius: 10px; padding: 9px 11px;
  }
  .field .k {
    font: 600 10px/1.2 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    letter-spacing: .12em; text-transform: uppercase; color: var(--muted);
  }
  .field .v { margin-top: 4px; font-size: 14px; color: #e2e8f0; word-break: break-word; }
  .reasons { margin: 14px 0 0; padding: 0; list-style: none; }
  .reasons li {
    border-left: 3px solid var(--line); padding: 7px 0 7px 11px;
    color: #cbd5e1; font-size: 14px;
  }
  .reasons li.ok { border-left-color: var(--green); color: #a7f3d0; }
  .reasons li.warn { border-left-color: var(--amber); }
  .reasons li.bad { border-left-color: var(--red); }
  .note { color: var(--muted); font-size: 13.5px; margin: 12px 0 0; }
  .code {
    margin: 14px 0 0; padding: 18px 20px; overflow-x: auto;
    background: #05070d; border: 1px solid var(--line); border-radius: 14px;
    font: 13.5px/1.65 ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    color: #cbd5e1;
  }
  .code .cm { color: #64748b; }
  .code .kw { color: var(--violet); }
  .code .fn { color: var(--cyan); }
  footer {
    border-top: 1px solid var(--line); padding: 24px 0 40px;
    color: var(--muted); font-size: 13.5px;
  }
  footer .wrap { display: flex; justify-content: space-between; gap: 14px; flex-wrap: wrap; }
  @media (max-width: 820px) {
    .flow { grid-template-columns: 1fr 1fr; }
    .grid { grid-template-columns: 1fr 1fr; }
    table.paths th:nth-child(3), table.paths td:nth-child(3) { display: none; }
  }
  @media (max-width: 520px) {
    .flow { grid-template-columns: 1fr; }
    .grid { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<header class="top">
  <div class="top-inner">
    <span class="mark">TrillionVerse Labs</span>
    <span class="sep">/</span>
    <span class="title">GTM Intake &amp; Policy Guardrail Gate</span>
    <span class="pill">Prototype v0.1.0</span>
  </div>
</header>
<main>
  <div class="wrap">
    <section>
      <div class="kicker">Standalone prototype / front-door triage</div>
      <h1>The front door for campaign requests.</h1>
      <p class="lede">
        A messy Slack message, email, or rough brief comes in. A parser structures it, deterministic
        code enforces the policy and SLA rules, and the request comes out as
        <b>APPROVED</b>, <b>FLAGGED</b>, or <b>ESCALATED</b> with an owner team, an SLA clock, and
        the exact reasons. The model never grades its own homework.
      </p>
      <div class="stats">
        <span class="stat"><b>__SCORE__</b> offline eval pass</span>
        <span class="stat"><b>0</b> API keys to run offline</span>
        <span class="stat"><b>8</b> cases / <b>7</b> rule paths</span>
      </div>
    </section>

    <section>
      <div class="section-head">
        <h2>How it works</h2>
        <p>Extraction may be an LLM or the built-in parser. The decision is always Python.</p>
      </div>
      <div class="flow">
        <div class="node"><div class="n">01 / IN</div><div class="t">Raw request</div><div class="d">Slack, email, or a rough brief.</div></div>
        <div class="node"><div class="n">02 / STRUCTURE</div><div class="t">Extract</div><div class="d">Nous Portal free model, or the offline heuristic parser.</div></div>
        <div class="node"><div class="n">03 / DECIDE</div><div class="t">Deterministic gate</div><div class="d">Required fields, confidence, compliance, budget.</div></div>
        <div class="node"><div class="n">04 / ROUTE</div><div class="t">SLA + owner</div><div class="d">Team, hours, reasons, and the verdict.</div></div>
      </div>
      <div class="arrow">&#8595;</div>
    </section>

    <section>
      <div class="section-head">
        <h2>Seven paths through the gate</h2>
        <p>Eight eval cases collapse to seven rule paths (TC-01 and TC-05 share the clean path).
           Click any row to see the real eval output. Full per-case data: <span class="mono">last_run.json</span>.</p>
      </div>
      <table class="paths">
        <thead>
          <tr><th scope="col">Path</th><th scope="col">Verdict</th><th scope="col">What trips it</th><th scope="col">Cases</th></tr>
        </thead>
        <tbody>
__ROWS__
        </tbody>
      </table>
      <div class="result" id="result" hidden aria-live="polite"></div>
    </section>

    <section>
      <div class="section-head">
        <h2>Run it yourself</h2>
        <p>Offline needs only <span class="mono">pyyaml</span> and no API key. Live extraction uses free Nous Portal models.</p>
      </div>
      <div class="code">
<span class="cm"># install (one dependency)</span><br>
pip install pyyaml<br><br>
<span class="cm"># full offline eval: 8 cases, no key, no LLM</span><br>
python evals/run_eval.py<br><br>
<span class="cm"># single request, offline parser</span><br>
python intake_gate.py "Launch Q1 Enterprise Webinar on 2027-02-15. Channel: webinar. Region: NA. Budget $8,000. Owner: Maya Lin."<br><br>
<span class="cm"># live: extraction via Nous Portal free models (NOUS_API_KEY required)</span><br>
export NOUS_API_KEY="your-nous-portal-key"<br>
python evals/run_eval.py --live
      </div>
    </section>
  </div>
</main>
<footer>
  <div class="wrap">
    <span>Built by Charlene for Lisa Martin · TVL prototype · v0.1.0</span>
    <span>Source: <span class="mono">gtm-intake-gate/</span> · <a href="last_run.json">eval output</a></span>
  </div>
</footer>
<script>
const DATA = __DATA__;
const resultEl = document.getElementById('result');
const rows = Array.from(document.querySelectorAll('tr.path-row'));

function esc(value) {
  return String(value).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function badge(verdict) {
  const cls = { APPROVED: 'ok', FLAGGED: 'warn', ESCALATED: 'bad' }[verdict] || '';
  return `<span class="badge ${cls}">${verdict}</span>`;
}

function reasonList(result) {
  const items = [];
  (result.escalated_reasons || []).forEach((r) => items.push(`<li class="bad">${esc(r)}</li>`));
  (result.flagged_reasons || []).forEach((r) => items.push(`<li class="warn">${esc(r)}</li>`));
  if (!items.length) items.push('<li class="ok">No escalation or flag reasons.</li>');
  return `<ul class="reasons">${items.join('')}</ul>`;
}

function field(label, value) {
  return `<div class="field"><div class="k">${label}</div><div class="v">${value}</div></div>`;
}

function render(pathId) {
  // All dynamic values come from our own eval fixture (last_run.json) or static
  // path labels; every free-text value is escaped with esc() before insertion.
  const path = DATA.paths.find((p) => p.id === pathId) || DATA.paths[0];
  const primary = DATA.cases[path.primary];
  if (!primary) return;
  rows.forEach((row) => row.classList.toggle('active', row.dataset.path === path.id));

  const e = primary.extracted || {};
  const budget = e.budget_usd == null ? '—' : `$${Number(e.budget_usd).toLocaleString()}`;
  const conf = e.confidence == null ? '—' : Number(e.confidence).toFixed(2);
  const cases = path.cases.map((id) => DATA.cases[id]).filter(Boolean);
  const note = path.note
    ? `<p class="note">${path.note}</p>`
    : (cases.length > 1
        ? `<p class="note">Also passes via this path: ${path.cases.filter((id) => id !== path.primary).map((id) => id).join(', ')}.</p>`
        : '');

  resultEl.hidden = false;
  resultEl.innerHTML = `
    <div class="result-top">
      ${badge(primary.actual)}
      <span class="result-title">${path.title}</span>
      <span class="result-sub">${path.cases.join(' · ')}</span>
    </div>
    <div class="grid">
      ${field('Route team', esc(primary.route_team || '—'))}
      ${field('SLA', primary.sla_hours == null ? '—' : `${primary.sla_hours} hours`)}
      ${field('Confidence', conf)}
      ${field('Budget', budget)}
      ${field('Campaign', esc(e.campaign_name || '—'))}
      ${field('Channel', esc(e.channel || '—'))}
      ${field('Region', esc(e.region || '—'))}
      ${field('Launch date', esc(e.launch_date || '—'))}
    </div>
    ${reasonList(primary)}
    ${note}
  `;
}

rows.forEach((row) => {
  row.addEventListener('click', () => render(row.dataset.path));
});
render('clean');
</script>
</body>
</html>
"""

    html = (
        html.replace("__ROWS__", rows_html)
        .replace("__DATA__", data_json)
        .replace("__SCORE__", f"{data['passed']}/{data['total']}")
    )
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    (OUT.parent / "last_run.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Wrote {OUT} ({len(html):,} bytes) from {RESULTS.name} ({data['passed']}/{data['total']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

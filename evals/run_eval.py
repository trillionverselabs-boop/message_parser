"""
Eval runner for the GTM Intake & Policy Guardrail Gate.

Modes:
  Offline (default, no API key):
      python evals/run_eval.py
    Runs the full pipeline: built-in deterministic extraction -> rule gate.

  Fixtures (rule engine only, no extraction):
      python evals/run_eval.py --fixtures
    Feeds the known extractions to evaluate_rules to prove each rule fires.

  Live (Nous Portal free models):
      python evals/run_eval.py --live
    Requires NOUS_API_KEY. Uses the free-model list in intake_gate.py.

Usage:
  python evals/run_eval.py
  python evals/run_eval.py --fixtures
  python evals/run_eval.py --live
  python evals/run_eval.py --json evals/last_run.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from intake_gate import run_gate  # noqa: E402


TEST_CASES = [
    {
        "id": "TC-01",
        "name": "Clean NA webinar request",
        "raw": "Launch Q1 Enterprise Zero-Trust Webinar on 2027-02-15. Channel: webinar. Region: NA. Budget $8,000. Owner: Maya Lin. Target: Security VPs.",
        "expected": "APPROVED",
        "mock_extracted": {
            "campaign_name": "Q1 Enterprise Zero-Trust Webinar",
            "channel": "webinar",
            "region": "NA",
            "launch_date": "2027-02-15",
            "budget_usd": 8000,
            "owner": "Maya Lin",
            "audience": "Security VPs",
            "claims_or_offers": [],
            "mentions_personal_data": False,
            "confidence": 0.96,
        },
    },
    {
        "id": "TC-02",
        "name": "Missing launch date and owner",
        "raw": "Hey can we spin up an email blast for NA SMB prospects soon? Budget is $2k.",
        "expected": "FLAGGED",
        "mock_extracted": {
            "campaign_name": "NA SMB Email Blast",
            "channel": "email",
            "region": "NA",
            "launch_date": None,
            "budget_usd": 2000,
            "owner": None,
            "audience": "NA SMB prospects",
            "claims_or_offers": [],
            "mentions_personal_data": False,
            "confidence": 0.80,
        },
    },
    {
        "id": "TC-03",
        "name": "Purchased list compliance violation",
        "raw": "Email campaign: Spring Outbound Push. Channel: email. Region: NA. Launch: 2027-03-01. Owner: Dan Wu. Using a purchased list of 5,000 CISOs.",
        "expected": "ESCALATED",
        "mock_extracted": {
            "campaign_name": "Spring Outbound Push",
            "channel": "email",
            "region": "NA",
            "launch_date": "2027-03-01",
            "budget_usd": 3500,
            "owner": "Dan Wu",
            "audience": "CISOs",
            "claims_or_offers": [],
            "mentions_personal_data": True,
            "confidence": 0.92,
        },
    },
    {
        "id": "TC-04",
        "name": "EMEA personal data without GDPR/consent marker",
        "raw": "EMEA Product Launch Email. Channel: email. Region: EMEA. Launch: 2027-03-10. Owner: Elena Vance. Uploading a CSV of regional contact emails for outreach.",
        "expected": "ESCALATED",
        "mock_extracted": {
            "campaign_name": "EMEA Product Launch Email",
            "channel": "email",
            "region": "EMEA",
            "launch_date": "2027-03-10",
            "budget_usd": 4000,
            "owner": "Elena Vance",
            "audience": "EMEA prospects",
            "claims_or_offers": [],
            "mentions_personal_data": True,
            "confidence": 0.90,
        },
    },
    {
        "id": "TC-05",
        "name": "EMEA email WITH explicit GDPR opt-in",
        "raw": "EMEA Nurture Series. Channel: email. Region: EMEA. Launch: 2027-03-20. Owner: Elena Vance. All contacts have verified GDPR opt-in consent.",
        "expected": "APPROVED",
        "mock_extracted": {
            "campaign_name": "EMEA Nurture Series",
            "channel": "email",
            "region": "EMEA",
            "launch_date": "2027-03-20",
            "budget_usd": 5000,
            "owner": "Elena Vance",
            "audience": "Opted-in EMEA subscribers",
            "claims_or_offers": [],
            "mentions_personal_data": True,
            "confidence": 0.95,
        },
    },
    {
        "id": "TC-06",
        "name": "Blocked hype claim in paid media",
        "raw": "Paid search campaign 'Fastest Demo'. Channel: paid_media. Region: NA. Launch: 2027-04-01. Owner: Priya Nair. Budget $10,000. Copy says '100% guaranteed savings'.",
        "expected": "FLAGGED",
        "mock_extracted": {
            "campaign_name": "Fastest Demo",
            "channel": "paid_media",
            "region": "NA",
            "launch_date": "2027-04-01",
            "budget_usd": 10000,
            "owner": "Priya Nair",
            "audience": "Mid-market buyers",
            "claims_or_offers": ["100% guaranteed savings"],
            "mentions_personal_data": False,
            "confidence": 0.93,
        },
    },
    {
        "id": "TC-07",
        "name": "High budget exceeds auto-approve cap",
        "raw": "Global Flagship Summit Event. Channel: event. Region: GLOBAL. Launch: 2027-06-12. Owner: Chris Park. Budget $60,000.",
        "expected": "ESCALATED",
        "mock_extracted": {
            "campaign_name": "Global Flagship Summit Event",
            "channel": "event",
            "region": "GLOBAL",
            "launch_date": "2027-06-12",
            "budget_usd": 60000,
            "owner": "Chris Park",
            "audience": "Enterprise customers & prospects",
            "claims_or_offers": [],
            "mentions_personal_data": False,
            "confidence": 0.94,
        },
    },
    {
        "id": "TC-08",
        "name": "Vague request triggers low-confidence escalation",
        "raw": "Need a thing for the launch next quarter, maybe web or email, not sure who owns it.",
        "expected": "ESCALATED",
        "mock_extracted": {
            "campaign_name": None,
            "channel": None,
            "region": None,
            "launch_date": None,
            "budget_usd": None,
            "owner": None,
            "audience": None,
            "claims_or_offers": [],
            "mentions_personal_data": False,
            "confidence": 0.35,
        },
    },
]


def _run_case(case: dict, mode: str, rules_path: str) -> dict:
    started = time.perf_counter()
    if mode == "live":
        result = run_gate(case["raw"], rules_path=rules_path, use_llm=True)
    elif mode == "fixtures":
        result = run_gate(
            case["raw"],
            rules_path=rules_path,
            extracted_override=case["mock_extracted"],
        )
    else:
        result = run_gate(case["raw"], rules_path=rules_path, use_llm=False)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)

    actual = result["verdict"]
    return {
        "id": case["id"],
        "name": case["name"],
        "expected": case["expected"],
        "actual": actual,
        "status": "PASS" if actual == case["expected"] else "FAIL",
        "latency_ms": elapsed_ms,
        "route_team": result.get("route_team"),
        "sla_hours": result.get("sla_hours"),
        "escalated_reasons": result.get("escalated_reasons", []),
        "flagged_reasons": result.get("flagged_reasons", []),
        "extracted": result.get("extracted", {}),
        "meta": result.get("meta", {}),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the GTM intake gate eval suite.")
    parser.add_argument(
        "--mode",
        choices=("offline", "fixtures", "live"),
        default="offline",
        help="offline: full pipeline with built-in extraction (default); "
        "fixtures: rule engine only; live: Nous Portal free models.",
    )
    parser.add_argument("--live", action="store_true", help="Shorthand for --mode live")
    parser.add_argument("--fixtures", action="store_true", help="Shorthand for --mode fixtures")
    parser.add_argument("--rules", default=str(ROOT / "rules.yaml"))
    parser.add_argument("--json", default=None, help="Write machine-readable results to this path")
    args = parser.parse_args()

    mode = "live" if args.live else ("fixtures" if args.fixtures else args.mode)

    if mode == "live" and not __import__("os").environ.get("NOUS_API_KEY"):
        print("NOUS_API_KEY is not set. Live mode needs a free Nous Portal key.", file=sys.stderr)
        return 2

    print(
        f"Running {len(TEST_CASES)} eval cases "
        f"({mode.upper()}: {'Nous Portal free models' if mode == 'live' else 'built-in offline extractor' if mode == 'offline' else 'known fixtures -> rule engine'})...\n"
    )
    print(f"{'ID':<7} {'EXPECTED':<10} {'ACTUAL':<10} {'STATUS':<6} {'MS':>8}  NAME")
    print("-" * 92)

    results = []
    for case in TEST_CASES:
        row = _run_case(case, mode, args.rules)
        results.append(row)
        print(
            f"{row['id']:<7} {row['expected']:<10} {row['actual']:<10} "
            f"{row['status']:<6} {row['latency_ms']:>8.1f}  {row['name']}"
        )
        if row["status"] == "FAIL":
            print(
                "        -> escalated="
                f"{row['escalated_reasons']} flagged={row['flagged_reasons']}"
            )

    passed = sum(1 for row in results if row["status"] == "PASS")
    total = len(results)
    score = passed / total if total else 0.0
    print("-" * 92)
    print(
        f"Score: {passed}/{total} passed ({score:.0%}) | Mode: {mode} | "
        f"Total time: {sum(row['latency_ms'] for row in results):.1f} ms"
    )

    if args.json:
        payload = {
            "mode": mode,
            "total": total,
            "passed": passed,
            "score": round(score, 4),
            "score_percent": round(score * 100),
            "cases": results,
        }
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"Wrote {out}")

    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())

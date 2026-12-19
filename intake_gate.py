#!/usr/bin/env python3
"""
GTM Intake & Policy Guardrail Gate
----------------------------------
Turns messy campaign requests (Slack, email, rough briefs) into structured JSON,
runs deterministic policy/SLA/compliance checks in code, and returns:
  - APPROVED   (ready for fulfillment with SLA tier + owner team)
  - FLAGGED    (missing required fields or policy issues -> human QA)
  - ESCALATED  (high-risk compliance trigger or low-confidence extraction)

Default provider: offline heuristic extraction. No API key and no LLM are needed
to run the gate. With --live, extraction calls Nous Portal (OpenAI-compatible)
using free models only; the LLM structures text, Python enforces every rule.

The LLM never decides APPROVED or ESCALATED.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError as exc:  # pragma: no cover - environment guard
    raise SystemExit("Missing dependency: install with `pip install pyyaml`") from exc


DEFAULT_BASE_URL = os.getenv("NOUS_BASE_URL", "https://inference-api.nousresearch.com/v1")

# Free Nous Portal text models. Order is preference; the first success wins.
# Never a paid model. Override with NOUS_MODEL (must be a free model).
DEFAULT_MODELS: list[str] = list(
    dict.fromkeys(
        m
        for m in (
            os.getenv("NOUS_MODEL", "").strip(),
            "qwen/qwen4-max:free",
            "tencent/hy4-flash:free",
            "upstage/solar-mini4:free",
        )
        if m
    )
)

EXTRACTION_KEYS = (
    "campaign_name",
    "channel",
    "region",
    "launch_date",
    "budget_usd",
    "owner",
    "audience",
    "claims_or_offers",
    "mentions_personal_data",
    "confidence",
)

REQUIRED_FALLBACK = (
    "campaign_name",
    "channel",
    "region",
    "launch_date",
    "owner",
)

EXTRACTION_SYSTEM_PROMPT = """
You are a strict GTM Campaign Operations intake parser.
Extract structured fields from the raw campaign request below.
Rules:
1. Return ONLY a single valid JSON object. No markdown fences, no commentary.
2. Never invent missing dates, budgets, regions, or owners. Use null if absent.
3. Set `confidence` between 0.0 and 1.0 reflecting how clear and complete the request is.

Required JSON schema:
{
  "campaign_name": string | null,
  "channel": string | null,          // e.g., email, webinar, paid_media, event, web, content
  "region": string | null,           // e.g., NA, EMEA, APAC, GLOBAL
  "launch_date": string | null,      // ISO YYYY-MM-DD if stated, else raw text or null
  "budget_usd": number | null,
  "owner": string | null,
  "audience": string | null,
  "claims_or_offers": string[],      // promotional claims, discounts, guarantees, stats
  "mentions_personal_data": boolean, // true if PII/lists/tracking/EU contacts mentioned
  "confidence": number               // 0.0 to 1.0
}
""".strip()


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------


def load_rules(rules_path: str = "rules.yaml") -> dict[str, Any]:
    path = Path(rules_path)
    if not path.exists():
        raise FileNotFoundError(f"Rules file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        rules = yaml.safe_load(fh) or {}
    if not isinstance(rules, dict):
        raise ValueError(f"Rules file must contain a mapping: {path}")
    return rules


# ---------------------------------------------------------------------------
# Offline extraction (deterministic; no LLM, no API key)
# ---------------------------------------------------------------------------

_VAGUE_RE = re.compile(
    r"\b(?:not sure|not certain|maybe|might work|a thing|something|some kind|tbd|who knows)\b",
    re.I,
)

_PII_RE = re.compile(
    r"\b(?:purchased\s+lists?|scraped(?:\s+emails)?|bought\s+lists?|csv|"
    r"contact\s+emails?|email\s+lists?|list\s+of\s+\d+|personal\s+data|"
    r"consumer\s+data|\bpii\b|uploading|contacts?|subscribers?)\b",
    re.I,
)

_DATE_RE = re.compile(r"\b(20\d{2})[-/](0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])\b")

_BUDGET_WITH_CONTEXT_RE = re.compile(
    r"budget[^0-9$]{0,25}\$\s*([\d][0-9,]*(?:\.[0-9]+)?)\s*(k|thousand|million)?\b",
    re.I,
)
_BUDGET_PLAIN_RE = re.compile(
    r"\$\s*([\d][0-9,]*(?:\.[0-9]+)?)\s*(k|thousand|million)?\b",
    re.I,
)

_CHANNEL_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bpaid[\s_-]?(?:search|media)\b", "paid_media"),
    (r"\bwebinar\b", "webinar"),
    (r"\bevent\b", "event"),
    (r"\bemail\b", "email"),
    (r"\bcontent\b", "content"),
    (r"\bweb\b", "web"),
)

_KNOWN_CHANNELS = {"email", "webinar", "paid_media", "event", "web", "content"}


def _money(text: str) -> float | None:
    match = _BUDGET_WITH_CONTEXT_RE.search(text) or _BUDGET_PLAIN_RE.search(text)
    if not match:
        return None
    value = float(match.group(1).replace(",", ""))
    suffix = (match.group(2) or "").lower()
    if suffix in ("k", "thousand"):
        value *= 1_000
    elif suffix == "million":
        value *= 1_000_000
    return value


def _date(text: str) -> str | None:
    match = _DATE_RE.search(text)
    if not match:
        return None
    year, month, day = match.groups()
    return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"


def _channel(text: str) -> str | None:
    explicit = re.search(r"\bchannel\s*[:\-]\s*([a-z_]+)", text, re.I)
    if explicit:
        candidate = explicit.group(1).lower()
        return candidate if candidate in _KNOWN_CHANNELS else None

    found: list[str] = []
    for pattern, name in _CHANNEL_PATTERNS:
        if re.search(pattern, text, re.I):
            found.append(name)
    found = list(dict.fromkeys(found))
    return found[0] if len(found) == 1 else None


def _region(text: str) -> str | None:
    explicit = re.search(
        r"\b(?:region|geo|market)\s*[:\-]?\s*(NA|EMEA|APAC|GLOBAL)\b", text, re.I
    )
    if explicit:
        return explicit.group(1).upper()
    for name in ("GLOBAL", "EMEA", "APAC", "NA"):
        if re.search(rf"\b{name}\b", text, re.I):
            return name
    return None


def _owner(text: str) -> str | None:
    match = re.search(
        r"\bowner\s*[:\-]\s*([A-Z][^.;,\n]{2,60})", text, re.I
    )
    if not match:
        return None
    name = re.split(
        r"\b(?:and|with|for|on|at|plus)\b", match.group(1), maxsplit=1
    )[0]
    name = name.strip().rstrip(".").strip()
    return name or None


def _name(text: str, region: str | None) -> str | None:
    quoted = re.search(r"['\"]([^'\"]{3,80})['\"]", text)
    if quoted:
        return quoted.group(1).strip()

    labelled = re.search(r"\bcampaign\s*[:\-]\s*([^.;]{3,120})", text, re.I)
    if labelled:
        return labelled.group(1).strip().rstrip(".")

    # Vague requests have no name; do not invent one.
    if _VAGUE_RE.search(text) and not labelled:
        return None

    cut = re.split(
        r"\b(?:on\s+20\d{2}-\d{2}-\d{2}|channel\s*[:\-]|region\s*[:\-]|"
        r"launch\s*[:\-]|budget\s*[:\-]?|owner\s*[:\-]|target\s*[:\-])",
        text,
        maxsplit=1,
        flags=re.I,
    )[0]

    name = cut.strip(" \t\r\n,;:-")
    name = re.sub(
        r"^(?:hey[, ]?\s*)?(?:can we|we need to|we'?ve to|let'?s|i'?d like to|please)?\s*"
        r"(?:spin up|create|launch|run|do|build)\s*(?:an?\s*)?",
        "",
        name,
        flags=re.I,
    )
    name = re.sub(r"[\s.?!,;:]+$", "", name).strip()
    name = re.sub(
        r"\b(?:soon|asap|next quarter|this quarter)\b$", "", name, flags=re.I
    ).strip()

    if re.search(r"email blast", name, re.I) and region:
        return f"{region} Email Blast"

    name = re.sub(r"\s+", " ", name).strip(" .;-")
    if 2 <= len(name.split()) <= 12 and len(name) <= 120:
        return name
    return None


def _confidence(name, channel, region, launch_date, owner, raw_lower: str) -> float:
    present = sum(
        value not in (None, "")
        for value in (name, channel, region, launch_date, owner)
    )
    score = 0.95 - 0.10 * (5 - present)
    if _VAGUE_RE.search(raw_lower) and present <= 3:
        score -= 0.60
    return round(max(0.05, min(0.99, score)), 2)


def extract_offline(raw_request: str) -> dict[str, Any]:
    """Deterministic extraction used when no LLM is available."""
    text = raw_request.strip()
    region = _region(text)
    name = _name(text, region)
    channel = _channel(text)
    launch_date = _date(text)
    owner = _owner(text)
    return {
        "campaign_name": name,
        "channel": channel,
        "region": region,
        "launch_date": launch_date,
        "budget_usd": _money(text),
        "owner": owner,
        "audience": None,
        "claims_or_offers": [],
        "mentions_personal_data": bool(_PII_RE.search(text)),
        "confidence": _confidence(name, channel, region, launch_date, owner, text.lower()),
    }


# ---------------------------------------------------------------------------
# Live extraction (Nous Portal, free models only)
# ---------------------------------------------------------------------------


def _normalise_extraction(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        raise ValueError("Extraction must be a JSON object")

    out: dict[str, Any] = {key: obj.get(key) for key in EXTRACTION_KEYS}

    claims = out.get("claims_or_offers")
    if claims is None:
        claims = []
    if not isinstance(claims, list):
        claims = [claims]
    out["claims_or_offers"] = [str(claim) for claim in claims]

    if not isinstance(out["mentions_personal_data"], bool):
        out["mentions_personal_data"] = bool(out["mentions_personal_data"])

    try:
        confidence = float(out["confidence"])
    except (TypeError, ValueError):
        confidence = 0.0
    out["confidence"] = max(0.0, min(1.0, confidence))

    for key in ("campaign_name", "channel", "region", "launch_date", "owner", "audience"):
        if out[key] is not None and not isinstance(out[key], str):
            out[key] = str(out[key])

    budget = out["budget_usd"]
    if isinstance(budget, str):
        try:
            budget = float(budget.replace("$", "").replace(",", ""))
        except ValueError:
            budget = None
    elif isinstance(budget, bool):
        budget = None
    out["budget_usd"] = budget

    return out


def _chat_once(raw_request: str, model: str, api_key: str) -> tuple[dict[str, Any], float]:
    url = f"{DEFAULT_BASE_URL.rstrip('/')}/chat/completions"
    payload = {
        "model": model,
        "temperature": 0.0,
        "messages": [
            {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
            {"role": "user", "content": raw_request},
        ],
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Nous Portal HTTP {exc.code}: {detail[:800]}") from exc

    latency_ms = round((time.perf_counter() - started) * 1000, 1)

    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError(f"Unexpected Nous Portal response shape: {body}") from exc

    # Strip markdown fences if a model wraps JSON anyway.
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.I).strip()

    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Model did not return valid JSON:\n{content[:1000]}") from exc

    return _normalise_extraction(parsed), latency_ms


def call_nous_portal(
    raw_request: str, model: str | None = None
) -> tuple[dict[str, Any], float]:
    """Call Nous Portal, trying free models in order until one succeeds."""
    api_key = os.getenv("NOUS_API_KEY", "").strip()
    if not api_key:
        raise EnvironmentError(
            "NOUS_API_KEY is not set. The gate runs offline with no key; "
            "for live extraction, export a free Nous Portal key first."
        )

    models = [model] if model else DEFAULT_MODELS
    models = list(dict.fromkeys(item for item in models if item))
    last_error: Exception | None = None

    for candidate in models:
        try:
            return _chat_once(raw_request, candidate, api_key)
        except urllib.error.HTTPError as exc:
            if exc.code in (401, 403):
                raise
            last_error = exc
        except Exception as exc:  # model drift, bad JSON, network
            last_error = exc
        time.sleep(0.8)

    raise RuntimeError(f"Nous Portal call failed with every configured model: {last_error}")


# ---------------------------------------------------------------------------
# Deterministic gate
# ---------------------------------------------------------------------------


def evaluate_rules(
    extracted: dict[str, Any], raw_text: str, rules: dict[str, Any]
) -> dict[str, Any]:
    """Deterministic policy & SLA gate. The LLM only structures text."""
    flagged: list[str] = []
    escalated: list[str] = []
    raw_lower = raw_text.lower()

    compliance = rules.get("compliance", {}) or {}
    thresholds = rules.get("thresholds", {}) or {}

    # 1. Confidence floor
    min_confidence = (rules.get("confidence", {}) or {}).get("min_auto_approve", 0.70)
    confidence = extracted.get("confidence")
    if not isinstance(confidence, (int, float)) or confidence < min_confidence:
        escalated.append(
            f"Low extraction confidence ({confidence} < {min_confidence})"
        )

    # 2. Required fields
    for field in rules.get("required_fields", REQUIRED_FALLBACK):
        value = extracted.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            flagged.append(f"Missing required field: {field}")

    # 3. High-risk compliance keywords (always escalate)
    for term in compliance.get("escalate_keywords", []):
        if term.lower() in raw_lower:
            escalated.append(f"Compliance trigger detected: '{term}'")

    # 4. Forbidden brand / hype terms (flag for copy QA)
    for term in compliance.get("blocked_claim_terms", []):
        if term.lower() in raw_lower:
            flagged.append(f"Blocked claim term detected: '{term}'")

    # 5. GDPR / PII check for EMEA or GLOBAL campaigns
    region = (extracted.get("region") or "").upper()
    if region in ("EMEA", "GLOBAL") and extracted.get("mentions_personal_data"):
        markers = compliance.get("gdpr_markers", ["opt-in", "consent", "gdpr"])
        if not any(marker.lower() in raw_lower for marker in markers):
            escalated.append(
                f"{region} campaign uses personal data without explicit consent/GDPR reference"
            )

    # 6. Budget escalation threshold
    max_budget = thresholds.get("max_auto_approve_budget_usd", 25000)
    budget = extracted.get("budget_usd")
    if isinstance(budget, (int, float)) and not isinstance(budget, bool) and budget > max_budget:
        escalated.append(
            f"Budget ${budget:,.0f} exceeds auto-approve cap (${max_budget:,.0f})"
        )

    # 7. Routing & SLA assignment
    channel = (extracted.get("channel") or "default").lower()
    sla_map = rules.get("sla_routing", {}) or {}
    route = sla_map.get(channel) or sla_map.get("default") or {
        "team": "GTM Marketing Ops Triage",
        "sla_hours": 48,
    }

    if escalated:
        verdict = "ESCALATED"
    elif flagged:
        verdict = "FLAGGED"
    else:
        verdict = "APPROVED"

    return {
        "verdict": verdict,
        "route_team": route.get("team"),
        "sla_hours": route.get("sla_hours"),
        "escalated_reasons": escalated,
        "flagged_reasons": flagged,
        "extracted": extracted,
    }


def run_gate(
    raw_request: str,
    rules_path: str = "rules.yaml",
    extracted_override: dict[str, Any] | None = None,
    use_llm: bool = False,
    model: str | None = None,
) -> dict[str, Any]:
    """Run the full gate.

    extracted_override: skip extraction (fixtures / rule-engine tests).
    use_llm: call Nous Portal; default is the offline heuristic extractor.
    """
    rules = load_rules(rules_path)

    if extracted_override is not None:
        extracted: dict[str, Any] = dict(extracted_override)
        latency_ms = 0.0
        provider = "fixture"
        active_model = "none"
    elif use_llm:
        extracted, latency_ms = call_nous_portal(raw_request, model=model)
        provider = "nous_portal"
        active_model = model or DEFAULT_MODELS[0]
    else:
        extracted = extract_offline(raw_request)
        latency_ms = 0.0
        provider = "offline_parser"
        active_model = "none"

    result = evaluate_rules(extracted, raw_request, rules)
    result["meta"] = {
        "provider": provider,
        "model": active_model,
        "latency_ms": latency_ms,
    }
    return result


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="GTM Intake & Policy Guardrail Gate (offline by default)."
    )
    parser.add_argument(
        "request",
        nargs="?",
        help="Raw campaign request, or a path to a text file.",
    )
    parser.add_argument(
        "--live",
        "--llm",
        dest="live",
        action="store_true",
        help="Use Nous Portal (free models) for extraction instead of the offline parser.",
    )
    parser.add_argument("--rules", default="rules.yaml", help="Path to rules.yaml")
    parser.add_argument("--model", default=None, help="Force a specific Nous model")
    parser.add_argument(
        "--fixture",
        default=None,
        help="JSON file with pre-extracted fields (rule-engine only, no extraction).",
    )
    args = parser.parse_args(argv)

    if args.fixture:
        if not args.request:
            parser.error("--fixture needs a raw request string or file path")
        extracted = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
        raw = (
            Path(args.request).read_text(encoding="utf-8")
            if Path(args.request).exists()
            else args.request
        )
        result = run_gate(
            raw,
            rules_path=args.rules,
            extracted_override=extracted,
        )
    elif not args.request:
        parser.print_help()
        return 2
    else:
        raw = (
            Path(args.request).read_text(encoding="utf-8")
            if Path(args.request).exists()
            else args.request
        )
        result = run_gate(
            raw,
            rules_path=args.rules,
            use_llm=args.live,
            model=args.model,
        )

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

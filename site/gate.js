/*
 * GTM Intake Gate - browser runtime (offline, deterministic).
 * Same rules and heuristics as intake_gate.py; no network, no API key.
 * UMD: works in the browser (window.GateGate) and in Node (require).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.GateGate = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const RULES = {
    confidence: { min_auto_approve: 0.7 },
    thresholds: { max_auto_approve_budget_usd: 25000 },
    required_fields: ["campaign_name", "channel", "region", "launch_date", "owner"],
    compliance: {
      escalate_keywords: [
        "purchased list",
        "scraped emails",
        "guaranteed roi",
        "unverified benchmark",
        "hipaa",
        "no opt-in",
      ],
      blocked_claim_terms: [
        "100% guaranteed",
        "risk-free",
        "number one in the world",
        "best-in-class",
      ],
      gdpr_markers: ["gdpr", "opt-in", "consent", "legitimate interest"],
    },
    sla_routing: {
      email: { team: "Lifecycle & Email Ops", sla_hours: 24 },
      webinar: { team: "Programs & Webinar Ops", sla_hours: 48 },
      paid_media: { team: "Paid Acquisition & Compliance", sla_hours: 24 },
      event: { team: "Field Marketing Ops", sla_hours: 72 },
      web: { team: "Web & Conversion Ops", sla_hours: 48 },
      content: { team: "Content & Editorial Ops", sla_hours: 48 },
      default: { team: "GTM Marketing Ops Triage", sla_hours: 48 },
    },
  };

  const VAGUE_RE =
    /\b(?:not sure|not certain|maybe|might work|a thing|something|some kind|tbd|who knows)\b/i;

  const PII_RE =
    /\b(?:purchased\s+lists?|scraped(?:\s+emails)?|bought\s+lists?|csv|contact\s+emails?|email\s+lists?|list\s+of\s+\d+|personal\s+data|consumer\s+data|\bpii\b|uploading|contacts?|subscribers?)\b/i;

  const DATE_RE =
    /\b(20\d{2})[-/](0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])\b/;

  const BUDGET_WITH_CONTEXT_RE =
    /budget[^0-9$]{0,25}\$\s*([\d][0-9,]*(?:\.[0-9]+)?)\s*(k|thousand|million)?\b/i;
  const BUDGET_PLAIN_RE =
    /\$\s*([\d][0-9,]*(?:\.[0-9]+)?)\s*(k|thousand|million)?\b/i;

  const CHANNEL_PATTERNS = [
    [/\bpaid[\s_-]?(?:search|media)\b/i, "paid_media"],
    [/\bwebinar\b/i, "webinar"],
    [/\bevent\b/i, "event"],
    [/\bemail\b/i, "email"],
    [/\bcontent\b/i, "content"],
    [/\bweb\b/i, "web"],
  ];

  const KNOWN_CHANNELS = new Set([
    "email",
    "webinar",
    "paid_media",
    "event",
    "web",
    "content",
  ]);

  function money(text) {
    const match =
      BUDGET_WITH_CONTEXT_RE.exec(text) || BUDGET_PLAIN_RE.exec(text);
    if (!match) return null;
    let value = Number(match[1].replace(/,/g, ""));
    const suffix = (match[2] || "").toLowerCase();
    if (suffix === "k" || suffix === "thousand") value *= 1000;
    else if (suffix === "million") value *= 1000000;
    return value;
  }

  function date(text) {
    const match = DATE_RE.exec(text);
    if (!match) return null;
    const year = Number(match[1]);
    const month = Number(match[2]);
    const day = Number(match[3]);
    return (
      String(year).padStart(4, "0") +
      "-" +
      String(month).padStart(2, "0") +
      "-" +
      String(day).padStart(2, "0")
    );
  }

  function channel(text) {
    const explicit = /\bchannel\s*[:\-]\s*([a-z_]+)/i.exec(text);
    if (explicit) {
      const candidate = explicit[1].toLowerCase();
      return KNOWN_CHANNELS.has(candidate) ? candidate : null;
    }
    const found = [];
    for (const [pattern, name] of CHANNEL_PATTERNS) {
      if (pattern.test(text)) found.push(name);
    }
    const unique = [...new Set(found)];
    return unique.length === 1 ? unique[0] : null;
  }

  function region(text) {
    const explicit = /\b(?:region|geo|market)\s*[:\-]?\s*(NA|EMEA|APAC|GLOBAL)\b/i.exec(
      text
    );
    if (explicit) return explicit[1].toUpperCase();
    for (const name of ["GLOBAL", "EMEA", "APAC", "NA"]) {
      if (new RegExp("\\b" + name + "\\b", "i").test(text)) return name;
    }
    return null;
  }

  function owner(text) {
    const match = /\bowner\s*[:\-]\s*([A-Z][^.;,\n]{2,60})/i.exec(text);
    if (!match) return null;
    const name = match[1]
      .split(/\b(?:and|with|for|on|at|plus)\b/, 1)[0]
      .trim()
      .replace(/\.+$/, "");
    return name || null;
  }

  function name(text, regionName) {
    const quoted = /['"]([^'"]{3,80})['"]/.exec(text);
    if (quoted) return quoted[1].trim();

    const labelled = /\bcampaign\s*[:\-]\s*([^.;]{3,120})/i.exec(text);
    if (labelled) return labelled[1].trim().replace(/\.$/, "");

    if (VAGUE_RE.test(text) && !labelled) return null;

    const cutMatch =
      /\b(?:on\s+20\d{2}-\d{2}-\d{2}|channel\s*[:\-]|region\s*[:\-]|launch\s*[:\-]|budget\s*[:\-]?|owner\s*[:\-]|target\s*[:\-])/i.exec(
        text
      );
    let value = cutMatch ? text.slice(0, cutMatch.index) : text;

    value = value.replace(/^[\t\r\n,;:-]+|[\t\r\n,;:-]+$/g, "");
    value = value.replace(
      /^(?:hey[, ]?\s*)?(?:can we|we need to|we'?ve to|let'?s|i'?d like to|please)?\s*(?:spin up|create|launch|run|do|build)\s*(?:an?\s*)?/i,
      ""
    );
    value = value.replace(/[\s.?!,;:]+$/, "").trim();
    value = value.replace(
      /\b(?:soon|asap|next quarter|this quarter)\b$/i,
      ""
    ).trim();

    if (/email blast/i.test(value) && regionName) {
      return regionName + " Email Blast";
    }

    value = value.replace(/\s+/g, " ").replace(/^[ .;-]+|[ .;-]+$/g, "");
    const words = value.split(/\s+/);
    if (words.length >= 2 && words.length <= 12 && value.length <= 120) {
      return value;
    }
    return null;
  }

  function confidence(nameValue, channelValue, regionValue, launchValue, ownerValue, rawLower) {
    const present = [
      nameValue,
      channelValue,
      regionValue,
      launchValue,
      ownerValue,
    ].filter((v) => v !== null && v !== "").length;
    let score = 0.95 - 0.1 * (5 - present);
    if (VAGUE_RE.test(rawLower) && present <= 3) score -= 0.6;
    return Math.max(0.05, Math.min(0.99, Math.round(score * 100) / 100));
  }

  function extractOffline(rawRequest) {
    const text = rawRequest.trim();
    const regionName = region(text);
    const nameValue = name(text, regionName);
    const channelValue = channel(text);
    const launchValue = date(text);
    const ownerValue = owner(text);
    return {
      campaign_name: nameValue,
      channel: channelValue,
      region: regionName,
      launch_date: launchValue,
      budget_usd: money(text),
      owner: ownerValue,
      audience: null,
      claims_or_offers: [],
      mentions_personal_data: PII_RE.test(text),
      confidence: confidence(
        nameValue,
        channelValue,
        regionName,
        launchValue,
        ownerValue,
        text.toLowerCase()
      ),
    };
  }

  function evaluateRules(extracted, rawText, rules) {
    const flagged = [];
    const escalated = [];
    const rawLower = rawText.toLowerCase();
    const compliance = rules.compliance || {};
    const thresholds = rules.thresholds || {};

    const minConfidence =
      (rules.confidence || {}).min_auto_approve || 0.7;
    const value = extracted.confidence;
    if (typeof value !== "number" || value < minConfidence) {
      escalated.push(
        "Low extraction confidence (" + value + " < " + minConfidence + ")"
      );
    }

    for (const field of rules.required_fields) {
      const fieldValue = extracted[field];
      if (fieldValue === null || (typeof fieldValue === "string" && !fieldValue.trim())) {
        flagged.push("Missing required field: " + field);
      }
    }

    for (const term of compliance.escalate_keywords || []) {
      if (rawLower.includes(term.toLowerCase())) {
        escalated.push("Compliance trigger detected: '" + term + "'");
      }
    }

    for (const term of compliance.blocked_claim_terms || []) {
      if (rawLower.includes(term.toLowerCase())) {
        flagged.push("Blocked claim term detected: '" + term + "'");
      }
    }

    const upperRegion = (extracted.region || "").toUpperCase();
    if (
      (upperRegion === "EMEA" || upperRegion === "GLOBAL") &&
      extracted.mentions_personal_data
    ) {
      const markers = compliance.gdpr_markers || ["opt-in", "consent", "gdpr"];
      if (!markers.some((marker) => rawLower.includes(marker.toLowerCase()))) {
        escalated.push(
          upperRegion +
            " campaign uses personal data without explicit consent/GDPR reference"
        );
      }
    }

    const maxBudget =
      thresholds.max_auto_approve_budget_usd || 25000;
    const budget = extracted.budget_usd;
    if (
      typeof budget === "number" &&
      typeof budget !== "boolean" &&
      budget > maxBudget
    ) {
      escalated.push(
        "Budget $" +
          budget.toLocaleString("en-US") +
          " exceeds auto-approve cap ($" +
          maxBudget.toLocaleString("en-US") +
          ")"
      );
    }

    const channelValue = (extracted.channel || "default").toLowerCase();
    const slaMap = rules.sla_routing || {};
    const route =
      slaMap[channelValue] ||
      slaMap.default || {
        team: "GTM Marketing Ops Triage",
        sla_hours: 48,
      };

    let verdict = "APPROVED";
    if (escalated.length) verdict = "ESCALATED";
    else if (flagged.length) verdict = "FLAGGED";

    return {
      verdict: verdict,
      route_team: route.team,
      sla_hours: route.sla_hours,
      escalated_reasons: escalated,
      flagged_reasons: flagged,
      extracted: extracted,
    };
  }

  return { RULES: RULES, extractOffline: extractOffline, evaluateRules: evaluateRules };
});

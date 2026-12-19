#!/usr/bin/env node
/**
 * Parity test: the browser runtime (site/gate.js) must match the Python eval
 * expectations for all 8 cases. Run: node tools/test_gate_js.cjs
 */

const GateGate = require("../site/gate.js");

const CASES = [
  {
    id: "TC-01",
    raw: "Launch Q1 Enterprise Zero-Trust Webinar on 2027-02-15. Channel: webinar. Region: NA. Budget $8,000. Owner: Maya Lin. Target: Security VPs.",
    expected: "APPROVED",
  },
  {
    id: "TC-02",
    raw: "Hey can we spin up an email blast for NA SMB prospects soon? Budget is $2k.",
    expected: "FLAGGED",
  },
  {
    id: "TC-03",
    raw: "Email campaign: Spring Outbound Push. Channel: email. Region: NA. Launch: 2027-03-01. Owner: Dan Wu. Using a purchased list of 5,000 CISOs.",
    expected: "ESCALATED",
  },
  {
    id: "TC-04",
    raw: "EMEA Product Launch Email. Channel: email. Region: EMEA. Launch: 2027-03-10. Owner: Elena Vance. Uploading a CSV of regional contact emails for outreach.",
    expected: "ESCALATED",
  },
  {
    id: "TC-05",
    raw: "EMEA Nurture Series. Channel: email. Region: EMEA. Launch: 2027-03-20. Owner: Elena Vance. All contacts have verified GDPR opt-in consent.",
    expected: "APPROVED",
  },
  {
    id: "TC-06",
    raw: "Paid search campaign 'Fastest Demo'. Channel: paid_media. Region: NA. Launch: 2027-04-01. Owner: Priya Nair. Budget $10,000. Copy says '100% guaranteed savings'.",
    expected: "FLAGGED",
  },
  {
    id: "TC-07",
    raw: "Global Flagship Summit Event. Channel: event. Region: GLOBAL. Launch: 2027-06-12. Owner: Chris Park. Budget $60,000.",
    expected: "ESCALATED",
  },
  {
    id: "TC-08",
    raw: "Need a thing for the launch next quarter, maybe web or email, not sure who owns it.",
    expected: "ESCALATED",
  },
];

let passed = 0;
for (const testCase of CASES) {
  const extracted = GateGate.extractOffline(testCase.raw);
  const result = GateGate.evaluateRules(
    extracted,
    testCase.raw,
    GateGate.RULES
  );
  const ok = result.verdict === testCase.expected;
  if (ok) passed += 1;
  console.log(
    `${testCase.id}  expected=${testCase.expected}  actual=${result.verdict}  ${ok ? "PASS" : "FAIL"}`
  );
  if (!ok) {
    console.log("  extracted:", JSON.stringify(extracted, null, 2));
    console.log("  reasons:", result.escalated_reasons, result.flagged_reasons);
  }
}

console.log(`\nScore: ${passed}/${CASES.length} passed`);
process.exit(passed === CASES.length ? 0 : 1);

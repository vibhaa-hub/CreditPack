import { test } from "node:test";
import assert from "node:assert/strict";
import { financialPrompt, qualityMessage } from "./src/financialPrompt.ts";

const issue = { severity: "BLOCK", period: "2026-12-20", values: [], description: "Review this entry" };

test("saved dealer and management figures use the correct source and date", () => {
  for (const [value, source] of [["dealer_stated", "dealer"], ["management", "management accounts"], ["unaudited_accounts", "unaudited accounts"]]) {
    const prompt = financialPrompt({ ...issue, kind: "basis", values: [{ value }] });
    assert.ok(prompt.detail.includes(source));
    assert.match(prompt.detail, /20 December 2026/);
    assert.match(prompt.question, /accept/);
  }
  assert.match(qualityMessage("unaudited statement 2026-12-20 (dealer-stated figures)", ""), /20 December 2026/);
});

test("different checks ask specific questions", () => {
  for (const [kind, field, match] of [
    ["tieout", "closing_cash", /closing cash/], ["tieout", "closing_stock", /current assets/],
    ["version", "turnover", /turnover/], ["continuity", "opening_cash", /previous closing/],
    ["subtotal", "Sales", /total/], ["cross_doc", "limit", /facility limit/],
    ["cross_doc", "total_borrowings", /drawn/], ["cross_doc", "closing_stock", /valuation/],
  ]) assert.match(financialPrompt({ ...issue, kind, field }).question, match);
});

test("interim accounts and unknown issues retain their context", () => {
  assert.equal(financialPrompt({ ...issue, kind: "basis", severity: "ADVISORY" }).detail, issue.description);
  assert.equal(financialPrompt({ ...issue, kind: "other" }).detail, issue.description);
});


test("request-only borrowing asks about missing evidence", () => {
  const review = { scenario: "request_only_borrowing", detail: "No documents were attached." };
  const prompt = financialPrompt({ ...issue, kind: "basis", review });
  assert.equal(prompt.detail, review.detail);
  assert.match(prompt.question, /without supporting documents/);
});

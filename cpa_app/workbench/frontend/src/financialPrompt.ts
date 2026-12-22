import type { ReconItem } from "./api";

const date = new Intl.DateTimeFormat("en-GB", { dateStyle: "long", timeZone: "UTC" });
export function financialText(text: string) {
  return text.replace(/\b\d{4}-\d{2}-\d{2}\b/g, value =>
    Number.isNaN(Date.parse(value)) ? value : date.format(new Date(value)));
}

const sources: Record<string, string> = {
  dealer_stated: "figures supplied by the dealer",
  management: "management accounts",
  unaudited_accounts: "unaudited accounts",
};

// Older saved quality notices contain only text. Keep unfamiliar notices visible.
export function qualityMessage(flag: string, action: string) {
  const text = financialText(flag);
  if (flag.startsWith("unaudited statement ")) {
    const period = text.slice("unaudited statement ".length).split(" (")[0];
    return `Unaudited financial information (${period}). See Financial checks for details.`;
  }
  if (flag.startsWith("one period only")) return "Only one year is available. Request the previous year’s accounts to compare performance.";
  if (flag.startsWith("missing period between")) return `Accounts are missing between ${text.slice("missing period between ".length)}. Request the missing accounts to compare performance.`;
  if (flag === "no financial statements recorded") return "No financial statements are available. Request the annual accounts.";
  if (flag.startsWith("basis precedence")) return "The most recently recorded version is used until the policy owner sets which accounts take priority.";
  if (flag.includes("versions held")) return `${text}. See Financial checks for differences between versions.`;
  if (flag.includes("interim ")) return `${text.split(":")[0]} — Interim figures are excluded from the financial ratios.`;
  if (action.startsWith("owner to reconcile")) return `${text}. Check the opening cash balance, money received and payments against the closing balance.`;
  return [text, action].filter(Boolean).join(". ");
}

export function financialPrompt(r: ReconItem) {
  const field = r.field?.replaceAll("_", " ") || "the reported amount";
  const period = r.period ? financialText(r.period) : "";
  const when = period ? ` for the period ending ${period}` : "";
  const review = (question: string, detail: string) => ({
    question, detail, input: "What explains the difference?",
    instruction: "If both figures are correct, explain why they differ and which figure to use.",
  });
  if (r.severity === "ADVISORY") {
    if (r.kind === "cross_doc" && r.field === "total_borrowings")
      return review("Borrowings could not be compared", "The policy owner needs to set how far apart the reporting dates can be.");
    if (r.kind === "continuity" && r.field === "net_worth")
      return review("Review the change in net worth", `Profit and dividends alone do not explain the change${when}. Check for other changes, such as a share issue or revaluation.`);
    return review("For information", financialText(r.description));
  }
  switch (r.kind) {
    case "basis": {
      if (r.review?.scenario === "request_only_borrowing" && r.review.detail) {
        return {
          question: "Can you accept this borrowing amount without supporting documents?",
          detail: r.review.detail,
          input: "Why can you rely on this amount?",
          instruction: "If you accept the amount, explain how you checked it or why the dealer's statement is enough.",
        };
      }
      const source = sources[String(r.values[0]?.value)] ?? "unaudited figures";
      return {
        question: "Can you accept these unaudited figures?",
        detail: r.review?.detail ?? `This review uses ${source}${period ? " (" + period + ")" : ""}.`,
        input: "Why are these figures acceptable?",
        instruction: "If you accept these figures, explain why you can rely on them without audited accounts.",
      };
    }
    case "tieout":
      if (r.field === "closing_stock")
        return review("Why is closing stock higher than current assets?", `Check that both figures come from the correct lines${when}.`);
      return review(`Why does the reported ${field} differ from the calculation?`,
        `Check the entries used to calculate ${field}${when}.`);
    case "subtotal":
      return review("Why don’t the individual amounts add up to the total?",
        `Check the entries for ${field}${period ? " (" + period + ")" : ""} against the stated total.`);
    case "continuity":
      return review(`Why does ${field} differ from the previous closing balance?`,
        `Check whether the closing balance was carried forward correctly${when}.`);
    case "version":
      return review(`Why do the accounts show different figures for ${field}?`,
        `Compare the two versions${when} and check which one is correct.`);
    case "cross_doc":
      if (r.field === "limit") return review("Which facility limit is correct?",
        "The current limit in the lending request differs from the facility record.");
      if (r.field === "total_borrowings") return review("Why is the amount drawn higher than total borrowings?",
        "Check whether the accounts include all borrowing with us and whether the reporting dates differ.");
      if (r.field === "closing_stock") return review("Why is the stock valuation higher than the stock in the accounts?",
        "Check the valuation dates and whether both figures cover the same stock.");
  }
  return review("Can you explain this financial issue?", financialText(r.description) || "Review the figures and their sources.");
}

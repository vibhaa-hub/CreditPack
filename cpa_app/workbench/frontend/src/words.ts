// Plain-language names for what the server sends as codes and internal identifiers. The server keeps the
// codes (they are in the audit trail and the specs); people see the words.
import { label, type Gap } from "./api";

// requirement and rule references such as REQ-092, BR-E04, ARCH-G08, DT-2, CALC-011, OQ-06, REQ-020/021
const CODE = String.raw`(?:REQ|BR|ARCH|DT|CALC|OQ|LR|DQ)-[A-Z]?\d+[a-z]?(?:[/.]\d+)*`;
const CODES = String.raw`${CODE}(?:\s*(?:,|/|and|&)\s*${CODE})*`;

/** Removes requirement codes from a sentence the server wrote, keeping its meaning. */
export function plain(text: string | null | undefined): string {
  if (!text) return "";
  return text
    .replace(new RegExp(String.raw`\s*\(\s*${CODES}\s*\)`, "g"), "")          // "... (BR-D01)"
    .replace(new RegExp(String.raw`\(\s*${CODES}\s*[:;,]\s*`, "g"), "(")       // "(REQ-092: needs ...)"
    .replace(new RegExp(String.raw`^\s*${CODES}\s*[:;,]?\s*`, "g"), "")        // "REQ-092: use when ..."
    .replace(new RegExp(String.raw`,?\s*${CODES}\b`, "g"), "")                 // any left in a sentence
    .replace(/\bNOT CONFIGURED\b/g, "not set in policy yet")
    .replace(/\bDT-5 validity periods\b/g, "validity periods")
    .replace(/\b[a-z]+(?:_[a-z0-9]+)+\b/g, (w) => w.replace(/_/g, " "))       // section and field names
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([.,;:)])/g, "$1")
    .trim();
}

/** A refusal from the server ("resolve discrepancy needs the role: Onboarding Analyst") as a short hint. */
export function whoCan(reason: string | null | undefined): string {
  const r = plain(reason);
  const m = r.match(/needs the role: (.+)$/);
  if (m) return `Only ${m[1].replace(/, ([^,]+)$/, " or $1")} can do this`;
  return r ? r[0].toUpperCase() + r.slice(1) : "";
}

// ---- gate ----
export const GATE: Record<string, string> = {
  PASS: "Ready to submit", ADVISORY: "Ready, with notes", BLOCK: "Blocked", BLOCKED: "Blocked",
};
export const RULES: Record<string, string> = {
  R1: "Missing or unresolved information", R2: "Checks not complete", R3: "Screening matches to review",
  R4: "Narrative not accepted", R5: "Figures that don't agree", R6: "Out-of-date information",
  R7: "For information", R8: "Ready",
};
export const ruleName = (r: string) => RULES[r] ?? r;

/** The case tab where a gap is fixed. */
export function gapTab(g: Gap): string {
  const r = g.reason.toLowerCase();
  const a = g.action.toLowerCase();
  if (g.rule === "R2" && a.includes("in evidence")) return "evidence";
  if (g.rule === "R2" || g.rule === "R3") return "checks";
  if (g.rule === "R4") return "narrative";
  if (g.rule === "R5") return /states (amount|[a-z_]+ \d)/.test(r) ? "narrative" : "analysis";
  if (/registry|duplicate party|credit reference/.test(r)) return "evidence";
  if (/template section|optional section/.test(r)) return "narrative";
  if (/lending request|pricing/.test(r)) return "request";
  return "documents";
}

export type RoleBadge = {
  label: string;
  color: "default" | "primary" | "secondary" | "info" | "warning" | "error";
};

/** The role(s) responsible for clearing a blocking gap in the Readiness table. */
export function gapRoles(g: Gap): RoleBadge[] {
  const a = g.action.toLowerCase();
  const r = g.reason.toLowerCase();
  if (a.includes("financial crime compliance") || r.includes("case halted")) {
    return [{ label: "Financial Crime Analyst", color: "error" }];
  }
  if (a.includes("onboarding / financial crime")) {
    return [
      { label: "Onboarding Analyst", color: "info" },
      { label: "Financial Crime Analyst", color: "warning" },
    ];
  }
  if (g.rule === "R3" || a.includes("financial crime analyst")) {
    return [{ label: "Financial Crime Analyst", color: "warning" }];
  }
  if (a.includes("onboarding analyst") || r.includes("registry discrepancy") || r.includes("registry verification")) {
    return [{ label: "Onboarding Analyst", color: "info" }];
  }
  if (a.includes("pricing authority") || r.includes("pricing")) {
    return [{ label: "Pricing Authority", color: "secondary" }];
  }
  return [{ label: "Case Owner", color: "primary" }];
}

/** Gaps an authorised exception can clear, as the server matches them (rule + item). */
export function exceptionable(g: Gap): boolean {
  if (!g.item) return false;
  return g.rule === "R2" || g.rule === "R6" || (g.rule === "R1" && g.item === "registry/manual_verification");
}

// ---- values that appear in chips and tables ----
const WORDS: Record<string, string> = {
  // checks and results
  kyc: "KYC", aml: "AML", idv: "ID verification", sanctions: "Sanctions", adverse_media: "Adverse media",
  cra: "Customer risk assessment", fca: "FCA register",
  clear: "Clear", potential_match: "Possible match", true_match: "Confirmed match", false_positive: "Not a match",
  idv_failed: "ID verification failed", unavailable: "Unavailable", not_found: "Not found",
  blocked_unresolved_name: "Held: name not confirmed",
  complete: "Complete", outstanding: "Outstanding", open: "Open", hold: "On hold", reperform: "Needs redoing",
  halted: "Halted", stale: "Out of date",
  // run states
  idle: "Not started", running: "Running", waiting: "Waiting for a worker", finished: "Finished",
  failed: "Failed", interrupted: "Interrupted",
  // workflows
  preparation: "Preparation", submission: "Submission", post_approval: "Post-approval",
  // registry and credit
  active: "Active", dissolved: "Dissolved", low_public_risk: "Low risk (public records)",
  elevated_public_risk: "Elevated risk (public records)", adverse_public_notice: "Adverse public notice",
  // reconciliation kinds
  tieout: "Totals check", subtotal: "Subtotal check", continuity: "Opening vs closing", version: "Versions differ",
  cross_doc: "Across documents", basis: "Accounts basis",
};
/** A plain word for an internal value; unknown values are tidied, never hidden. */
export const nice = (v: unknown): string => {
  const s = v == null ? "" : String(v);
  return WORDS[s] ?? WORDS[s.toLowerCase()] ?? label(s);
};

// ---- agents (what the audit trail and the progress bar name) ----
const AGENTS: Record<string, string> = {
  intake_classifier_agent: "Intake", entity_structure_agent: "Entity & ownership",
  document_ingestion_agent: "Document reading", bureau_external_agent: "Screening & registry",
  dd_sanctions_agent: "Sanctions screening", dd_identity_agent: "Identity & KYC",
  dd_adverse_media_agent: "Adverse media",
  dd_summary_agent: "Due diligence summary", gap_consolidator_agent: "Gap review",
  pack_request_agent: "Lending request", financial_analysis_agent: "Financial analysis",
  nd_critic_agent: "Narrative drafting", pack_validation_agent: "Pack validation",
  submission_agent: "Submission", post_approval_agent: "Post-approval",
};
export const agentName = (a: string) => AGENTS[a] ?? label(a.replace(/_agent$/, ""));

// ---- tools (the audit trail) ----
const TOOLS: Record<string, string> = {
  companies_house_lookup: "Companies House lookup", compare_with_registry: "Compare with Companies House",
  sanctions_screen: "Sanctions screening", adverse_media_search: "Adverse media search",
  credit_reference_lookup: "Credit reference lookup", run_completeness_gate: "Readiness check",
  get_requirement_checklist: "Requirement checklist", transmit_pack: "Send pack to Credit",
  import_ixbrl_accounts: "Import filed accounts", record_cra: "Record risk assessment",
  record_verification: "Record identity verification", document_outline: "Inspect document",
  read_document: "Read document", read_pages: "Read document pages", read_table: "Read document table",
  find_in_document: "Search document", verify_total: "Check table total",
  assess_staleness: "Check information age", lookup_held_data: "Check held records",
  list_info_gaps: "Check information gaps", initiate_handoffs: "Start post-approval handoffs",
  check_case_closure: "Check case closure", next_review_date: "Calculate next review date",
};
export const toolName = (t: string) => TOOLS[t] ?? label(t);

// ---- audit actions ----
const ACTIONS: Record<string, string> = {
  tool_called: "Tool used", tool_result: "Tool result", human_decision: "Decision", agent_complete: "Agent finished",
  run_started: "Run started", run_finished: "Run finished", run_failed: "Run failed", awaiting_humans: "Waiting on people",
  submission_gate: "Submission check", submission_blocked: "Submission blocked", credit_query_raised: "Credit query",
  credit_query_resolved: "Query resolved", access_denied: "Refused", process_failure: "Refused (out of date)",
  request_captured: "Request captured", signed_in: "Signed in", signed_out: "Signed out",
  screening_reused: "Reused screening", registry_finalized: "Registry check", dt1_decisions: "DT-1 evaluation",
};
export const actionName = (a: string) => ACTIONS[a] ?? label(a);

// ---- dates ----
function parseIso(iso: string | null | undefined): Date | null {
  if (!iso) return null;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? null : d;
}

/** Local calendar date (YYYY-MM-DD) so the displayed date always matches ago(). */
export function localDate(iso: string | null | undefined): string {
  const d = parseIso(iso);
  if (!d) return iso?.slice(0, 10) ?? "";
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

/** Calendar-day difference in the user's local timezone (never shows "today" for yesterday's date). */
export function ago(iso: string | null | undefined): string {
  const d = parseIso(iso);
  if (!d) return "";
  const now = new Date();
  const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const dateUtc = Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  const days = Math.round((todayUtc - dateUtc) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 60) return `${days} days ago`;
  return `${Math.floor(days / 30)} months ago`;
}

import { Fragment, useMemo, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Box, Button, Chip, Collapse, IconButton, InputAdornment, LinearProgress, Stack,
  Table, TableBody, TableCell, TableContainer, TableHead, TableRow, TextField,
  Tooltip, Typography,
} from "@mui/material";
import AccountTreeIcon from "@mui/icons-material/AccountTree";
import KeyboardArrowDownIcon from "@mui/icons-material/KeyboardArrowDown";
import KeyboardArrowRightIcon from "@mui/icons-material/KeyboardArrowRight";
import SearchIcon from "@mui/icons-material/Search";
import { api, fmtMoney, label, type AuditEvent, type CaseDetail, type Party } from "../api";
import { Empty, Section } from "./bits";
import { actionName, agentName, GATE, nice, plain, ruleName, toolName } from "../words";
import AuditWorkflowModal from "./workflow/AuditWorkflowModal";

type Props = { d: CaseDetail };
type ActorFilter = "all" | "human" | "agent" | "system" | "issues";

type Tag = { text: string; color?: "default" | "primary" | "secondary" | "success" | "warning" | "error" | "info"; variant?: "filled" | "outlined" };
type EventSummary = {
  primary?: string;
  secondary?: string;
  tags?: Tag[];
  searchText: string;
};

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Rec = Record<string, any>;

function str(v: unknown): string {
  if (v == null) return "";
  if (typeof v === "string") return v;
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  return "";
}

function trunc(s: string): string {
  return s.replace(/\s+/g, " ").trim();
}

function money(v: unknown, currency = "£"): string {
  if (typeof v === "number" && Number.isFinite(v)) {
    const prefix = currency === "GBP" || currency === "£" ? "£" : `${currency} `;
    return `${prefix}${fmtMoney(v)}`;
  }
  return str(v);
}

function partyName(partyId: unknown, parties: Map<string, Party>, fallbackName?: unknown): string {
  const id = str(partyId);
  const found = id ? parties.get(id) : undefined;
  const name = str(fallbackName) || found?.name;
  return name || id || "";
}

function docName(docId: unknown, docs: Map<string, string>, fallbackFilename?: unknown): string {
  const fn = str(fallbackFilename);
  if (fn) return fn;
  const id = str(docId);
  if (!id) return "document";
  return docs.get(id) || (id.startsWith("doc-") ? "uploaded document" : id);
}

const FILE_KINDS: Record<string, string> = {
  docx: "Word document",
  doc: "Word document",
  pdf: "PDF",
  xlsx: "Excel workbook",
  xls: "Excel workbook",
  csv: "CSV spreadsheet",
  txt: "Text file",
  eml: "Email",
  html: "iXBRL / HTML",
  htm: "iXBRL / HTML",
  xhtml: "iXBRL / HTML",
  png: "Image",
  jpg: "Image",
  jpeg: "Image",
  tif: "Image",
  tiff: "Image",
};

function fileKindLabel(kind: unknown): string {
  const k = str(kind).toLowerCase();
  return FILE_KINDS[k] || (k ? k.toUpperCase() : "");
}

function tableLabel(tableId: unknown): string {
  const t = str(tableId).trim();
  if (!t) return "table";
  const m = t.match(/^T(\d+)$/i);
  return m ? `table ${m[1]}` : `table ${t}`;
}

function cleanErrorMessage(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  const decMatch = trimmed.match(/^decision language not allowed in pack(?:\s*\([^)]*\))?:\s*(.+)$/i);
  if (decMatch) {
    const parts = decMatch[1]
      .split(";")
      .map((s) => s.trim())
      .filter(Boolean);
    const unique: string[] = [];
    for (const p of parts) {
      const lower = p.toLowerCase();
      if (!unique.some((u) => u.toLowerCase().includes(lower) || lower.includes(u.toLowerCase()))) {
        unique.push(p);
      } else {
        // Keep the shorter, more specific quoted phrase if a longer list already contained it
        const idx = unique.findIndex((u) => u.toLowerCase().includes(lower) && u.length > p.length);
        if (idx >= 0) unique[idx] = p;
      }
    }
    const flagged = unique.map((u) => `"${u}"`).join(", ");
    return flagged
      ? `Pack narrative cannot include credit decision language (flagged: ${flagged})`
      : "Pack narrative cannot include credit decision language";
  }
  const cleaned = plain(trimmed);
  return cleaned ? cleaned[0].toUpperCase() + cleaned.slice(1) : trimmed;
}

function resultColor(status: string | null | undefined): Tag["color"] {
  const s = (status || "").toLowerCase();
  if (["ok", "clear", "pass", "active", "matched", "complete", "verified", "current", "fresh"].includes(s)) return "success";
  if (["error", "blocked", "block", "true_match", "true match", "idv_failed", "not_found", "failed", "halted", "unverified", "not_verified"].includes(s)) return "error";
  if (["potential_match", "pending_human", "advisory", "unavailable", "blocked_unresolved_name", "hold", "warning", "stale", "out_of_date"].includes(s)) return "warning";
  return "default";
}

const NOISE_KEYS = new Set([
  "status", "note", "doc_id", "party_id", "truncated", "total_chars",
  "method", "sha256", "run_id", "snapshot_id", "offset", "next_offset",
  "next_row", "next_page",
]);

function compactKv(
  obj: Rec | null | undefined,
  omit: string[] = [],
  parties?: Map<string, Party>,
  docs?: Map<string, string>,
): string {
  if (!obj || typeof obj !== "object") return "";
  const skip = new Set([...NOISE_KEYS, ...omit]);
  const parts: string[] = [];

  if (obj.party_id && !omit.includes("party_id") && parties) {
    const p = partyName(obj.party_id, parties, obj.party_name ?? obj.party);
    if (p) parts.push(p);
  }
  if ((obj.doc_id || obj.filename) && !omit.includes("doc_id") && !omit.includes("filename") && docs) {
    const dName = docName(obj.doc_id, docs, obj.filename);
    if (dName && dName !== "document") parts.push(dName);
    skip.add("filename");
  }

  for (const [k, v] of Object.entries(obj)) {
    if (skip.has(k) || v == null || v === "") continue;
    if (typeof v === "string") parts.push(`${nice(k)}: ${trunc(plain(v))}`);
    else if (typeof v === "number" || typeof v === "boolean") parts.push(`${nice(k)}: ${v}`);
    else if (Array.isArray(v)) {
      if (v.length === 0) continue;
      if (v.every((x) => typeof x === "string" || typeof x === "number")) {
        parts.push(`${nice(k)}: ${trunc(v.map((x) => plain(String(x))).join(", "))}`);
      } else {
        parts.push(`${nice(k)}: ${v.length} item${v.length === 1 ? "" : "s"}`);
      }
    }
    if (parts.length >= 4) break;
  }
  return parts.join(" · ");
}

function summarizeToolEvent(e: AuditEvent, parties: Map<string, Party>, docs: Map<string, string>): EventSummary {
  const tool = e.tool || "";
  const args = (e.args ?? {}) as Rec;
  const det = (e.detail ?? {}) as Rec;
  const isCall = e.action === "tool_called";
  const src = isCall ? args : det;

  // Error result shortcut
  if (!isCall && (e.result_status === "error" || e.result_status === "blocked")) {
    const rawMsg = str(det.message) || str(det.reason) || str(det.error) || compactKv(det, [], parties, docs);
    const msg = cleanErrorMessage(rawMsg);
    return {
      primary: msg ? trunc(msg) : "Action could not be completed",
      tags: e.result_status === "blocked" ? [{ text: "Blocked", color: "error" }] : undefined,
      searchText: `${msg} ${rawMsg}`,
    };
  }

  switch (tool) {
    case "register_case": {
      const types: string[] = Array.isArray(src.case_types) ? src.case_types : [];
      const dealer = str(src.dealer_name);
      const reg = str(src.registered_number);
      const cid = str(det.case_id);
      const primary = [cid && `Case ${cid}`, dealer && `${dealer}${reg ? ` (#${reg})` : ""}`].filter(Boolean).join(" — ")
        || (isCall ? "Registering case" : "Case registered");
      const secondary = [src.source && `Source: ${src.source}`, src.owner && `Owner: ${src.owner}`].filter(Boolean).join(" · ");
      const tags: Tag[] = types.map((t) => ({ text: label(t), color: "primary", variant: "outlined" }));
      return { primary, secondary, tags, searchText: `${primary} ${secondary} ${types.join(" ")}` };
    }

    case "get_requirement_checklist": {
      if (isCall) return { primary: "Working out what this type of case needs", searchText: "requirement checklist" };
      const cl = (det.checklist ?? {}) as Rec;
      const req = Object.entries(cl).filter(([, v]) => v === "R").map(([k]) => label(k));
      const cond = Object.entries(cl).filter(([, v]) => v === "C").map(([k]) => label(k));
      const primary = req.length ? `Required (${req.length}): ${req.join(", ")}` : "Checklist generated";
      const secondary = cond.length ? `Conditional (${cond.length}): ${cond.join(", ")}` : undefined;
      return { primary, secondary, searchText: `${primary} ${secondary ?? ""}` };
    }

    case "find_related_cases": {
      if (isCall) return { primary: "Checking for open or recent related cases for this dealer", searchText: "related cases" };
      const rel = Array.isArray(det.related_cases) ? det.related_cases : [];
      const primary = rel.length === 0
        ? "No related cases found"
        : `${rel.length} related case${rel.length === 1 ? "" : "s"}: ${rel.map((r: Rec) => r.case_id).filter(Boolean).join(", ")}`;
      const secondary = det.recency_window ? `Recency window: ${det.recency_window}` : undefined;
      return { primary, secondary, searchText: `${primary} ${secondary ?? ""}` };
    }

    case "record_party": {
      const name = str(src.name) || partyName(det.party_id, parties);
      const roles = Array.isArray(src.roles) ? src.roles.join(", ") : str(src.role);
      const pct = src.pct != null ? `${src.pct}%` : "";
      const primary = name || "Party recorded";
      const secondary = [roles && nice(roles), pct, src.dob && `DOB ${src.dob}`, src.nationality, src.source && `from ${src.source}`]
        .filter(Boolean).join(" · ");
      const tags: Tag[] = [];
      if (det.possible_duplicate) tags.push({ text: "Possible duplicate", color: "warning" });
      if (det.merged) tags.push({ text: "Merged", color: "info", variant: "outlined" });
      return { primary, secondary, tags, searchText: `${primary} ${secondary}` };
    }

    case "record_verification": {
      const p = partyName(src.party_id ?? args.party_id, parties);
      const rawOutcome = str(src.outcome ?? args.outcome);
      const evRef = str(src.evidence_ref ?? args.evidence_ref);
      const m = rawOutcome.match(/^(verified|unverified|not verified|failed|pending)\s*(?:[-–—:]\s*)?(.*)$/i);
      const tagWord = m ? nice(m[1].toLowerCase().replace(/\s+/g, "_")) : "";
      const rest = m ? m[2].trim() : rawOutcome;
      const primary = [p, rest ? trunc(plain(rest)) : (isCall ? "Recording verification" : "Verification recorded")]
        .filter(Boolean).join(" — ");
      const secondary = evRef ? `Source: ${trunc(plain(evRef))}` : undefined;
      const tags: Tag[] = tagWord ? [{ text: tagWord, color: resultColor(tagWord) }] : [];
      return { primary, secondary, tags, searchText: `${primary} ${tagWord} ${secondary ?? ""}` };
    }

    case "companies_house_lookup": {
      if (isCall) {
        const reg = str(args.registered_number);
        const primary = reg ? `Querying Companies House for company #${reg}` : "Querying Companies House";
        return { primary, searchText: primary };
      }
      const ent = (det.entity ?? {}) as Rec;
      const dirs = Array.isArray(det.directors) ? det.directors.length : null;
      const pscs = Array.isArray(det.shareholders) ? det.shareholders.length : null;
      const status = str(det.company_status || det.status);
      const primary = ent.name ? `${ent.name}${ent.registered_number ? ` (#${ent.registered_number})` : ""}` : `Registry lookup: ${status || "completed"}`;
      const secondary = [
        dirs != null && `${dirs} active director${dirs === 1 ? "" : "s"}`,
        pscs != null && `${pscs} PSC${pscs === 1 ? "" : "s"}`,
        det.provider && `via ${det.provider}`,
      ].filter(Boolean).join(" · ");
      const tags: Tag[] = status ? [{ text: label(status), color: resultColor(status) }] : [];
      return { primary, secondary, tags, searchText: `${primary} ${secondary} ${status}` };
    }

    case "compare_with_registry": {
      if (isCall) return { primary: "Comparing supplied entity & party details against Companies House", searchText: "compare registry companies house" };
      const discs = Array.isArray(det.discrepancies) ? det.discrepancies : [];
      const added = Array.isArray(det.added_parties) ? det.added_parties : [];
      const primary = discs.length === 0
        ? "All supplied details matched the registry"
        : `${discs.length} registry discrepanc${discs.length === 1 ? "y" : "ies"} raised`;
      const secondary = [
        added.length > 0 && `${added.length} additional CH officer${added.length === 1 ? "" : "s"}/PSC added`,
        discs.slice(0, 2).map((x: Rec) => `${x.field}: ${x.supplied ?? "missing"} vs ${x.registry ?? "missing"}`).join("; "),
      ].filter(Boolean).join(" · ");
      const tags: Tag[] = discs.length > 0
        ? [{ text: `${discs.length} discrepancy`, color: "warning" }]
        : [{ text: "Matched", color: "success", variant: "outlined" }];
      return { primary, secondary, tags, searchText: `${primary} ${secondary}` };
    }

    case "sanctions_screen":
    case "adverse_media_search": {
      const checkLabel = tool === "sanctions_screen" ? "UK Sanctions" : "Adverse Media";
      const p = partyName(src.party_id ?? args.party_id, parties, src.party_name ?? src.party);
      if (isCall) {
        const primary = `Screening ${p || "party"} against ${checkLabel}`;
        return { primary, searchText: primary };
      }
      const res = str(det.result);
      const hits = Array.isArray(det.evidence_items) ? det.evidence_items.length : (typeof det.hits === "number" ? det.hits : 0);
      const primary = `${p || "Party"} — ${checkLabel}`;
      const secondary = [
        det.list_version && `List ${det.list_version}`,
        det.provider && str(det.provider),
        hits > 0 && `${hits} evidence item${hits === 1 ? "" : "s"}`,
        det.reason && trunc(plain(str(det.reason))),
      ].filter(Boolean).join(" · ");
      const tags: Tag[] = res ? [{ text: nice(res), color: resultColor(res) }] : [];
      return { primary, secondary, tags, searchText: `${primary} ${res} ${secondary}` };
    }

    case "record_check_result": {
      const p = partyName(src.party_id ?? args.party_id, parties, src.party_name ?? src.party);
      const chk = nice(src.check ?? args.check);
      const res = str(src.result ?? args.result);
      const toolUsed = str(src.tool_used ?? args.tool_used);
      const primary = `${p || "Party"} · ${chk || "Check"}`;
      const secondary = [toolUsed && `via ${toolUsed}`, det.message && trunc(plain(str(det.message))), src.evidence_ref && `Source: ${trunc(plain(str(src.evidence_ref)))}`]
        .filter(Boolean).join(" · ");
      const tags: Tag[] = res ? [{ text: nice(res), color: resultColor(res) }] : [];
      return { primary, secondary, tags, searchText: `${primary} ${chk} ${res} ${secondary}` };
    }

    case "request_hit_disposition": {
      const p = partyName(src.party_id ?? args.party_id, parties);
      const chk = str(src.check ?? args.check);
      const primary = `Routed ${p || "party"} (${chk || "hit"}) to Financial Crime Analyst for disposition`;
      return { primary, tags: [{ text: "Awaiting disposition", color: "warning" }], searchText: primary };
    }

    case "check_register": {
      if (isCall) return { primary: "Reviewing mandatory check register status", searchText: "check register" };
      const lines = Array.isArray(det.register) ? det.register : Array.isArray(det.checks) ? det.checks : [];
      if (lines.length) {
        const complete = lines.filter((x: Rec) => x.status === "complete").length;
        const hold = lines.filter((x: Rec) => x.status === "hold").length;
        const open = lines.length - complete - hold;
        const primary = `${lines.length} checks: ${complete} complete, ${open} open${hold ? `, ${hold} on hold` : ""}`;
        return { primary, searchText: primary };
      }
      return { primary: compactKv(det) || "Check register evaluated", searchText: compactKv(det) };
    }

    case "record_lending_request": {
      const fac = str(args.facility_type || det.facility_type);
      const amt = args.amount ?? det.amount;
      const cur = args.current_limit ?? det.current_limit;
      const purpose = str(args.purpose || det.purpose);
      const primary = isCall
        ? `${label(fac || "facility")} facility — ${money(amt)}${cur != null ? ` (current limit ${money(cur)})` : ""}`
        : `Lending request recorded${det.note ? ` · ${det.note}` : ""}`;
      const secondary = purpose ? trunc(purpose) : undefined;
      const tags: Tag[] = fac ? [{ text: label(fac), color: "info", variant: "outlined" }] : [];
      return { primary, secondary, tags, searchText: `${primary} ${secondary ?? ""}` };
    }

    case "request_pricing_authorisation": {
      const primary = isCall ? "Requesting pricing & terms authorisation" : `Awaiting pricing authority (preparer: ${det.preparer ?? "owner"})`;
      return { primary, tags: [{ text: "Human gate", color: "warning", variant: "outlined" }], searchText: primary };
    }

    case "request_submission_authorisation": {
      const primary = isCall ? "Requesting submission authorisation from case owner" : `Awaiting submission authorisation from ${det.authoriser ?? "case owner"}`;
      return { primary, tags: [{ text: "Human gate", color: "warning", variant: "outlined" }], searchText: primary };
    }

    case "run_completeness_gate": {
      if (isCall) return { primary: "Checking whether the pack is ready to submit", searchText: "readiness check completeness gate" };
      const gate = str(det.gate);
      const rule = str(det.deciding_rule);
      const comp = str(det.completeness);
      const gaps = Array.isArray(det.gaps) ? det.gaps.length : 0;
      const adv = Array.isArray(det.advisories) ? det.advisories.length : 0;
      const primary = `Pack ${comp || "—"} complete${rule && gate === "BLOCK" ? ` · first blocker: ${ruleName(rule)}` : ""}`;
      const secondary = `${gaps} blocking gap${gaps === 1 ? "" : "s"}, ${adv} advisor${adv === 1 ? "y" : "ies"}`;
      const tags: Tag[] = gate ? [{ text: GATE[gate] ?? gate, color: resultColor(gate) }] : [];
      return { primary, secondary, tags, searchText: `${gate} ${primary} ${secondary}` };
    }

    case "transmit_pack": {
      if (isCall) return { primary: "Transmitting credit pack to Credit", searchText: "transmit pack" };
      const primary = `Pack v${det.pack_version ?? "?"} submitted by ${det.by ?? "owner"}`;
      const secondary = det.sha256 ? `SHA-256 ${str(det.sha256).slice(0, 12)}… · ${str(det.receipt)}` : str(det.receipt);
      return { primary, secondary, tags: [{ text: "Submitted", color: "success" }], searchText: `${primary} ${secondary}` };
    }

    case "record_info_item": {
      const cls = str(args.info_class || det.info_class);
      const val = str(args.value || det.value);
      const primary = cls ? `${nice(cls)}: ${trunc(val)}` : trunc(val || "Information item recorded");
      const secondary = [args.source && `Source: ${args.source}`, args.provider, args.confidence && `confidence: ${args.confidence}`]
        .filter(Boolean).join(" · ");
      return { primary, secondary, searchText: `${primary} ${secondary}` };
    }

    case "record_financial_statement":
    case "record_statement_from_cells":
    case "import_ixbrl_accounts": {
      const period = str(src.period_end || args.period_end);
      const basis = str(src.basis || args.basis || (src.audited === true ? "audited" : src.audited === false ? "unaudited" : ""));
      const ccy = str(src.currency || args.currency);
      const doc = docName(args.doc_id || det.doc_id, docs, det.filename || args.filename);
      const primary = tool === "import_ixbrl_accounts"
        ? (isCall ? `Importing filed accounts from ${doc}` : `Imported filed accounts${period ? ` (period ending ${period})` : ""}`)
        : `${period ? `Period ending ${period}` : "Financial statement"}${basis ? ` · ${nice(basis)}` : ""}${ccy ? ` (${ccy})` : ""}`;
      const secondary = src.source ? `Source: ${src.source}` : (doc !== "document" ? `From ${doc}` : undefined);
      return { primary, secondary, searchText: `${primary} ${secondary ?? ""}` };
    }

    case "record_facility": {
      const line = str(args.lending_line || det.lending_line);
      const primary = line
        ? `${line}: drawn ${money(args.drawn)} / limit ${money(args.limit)}`
        : "Borrowing facility recorded";
      const secondary = [det.utilisation && `Utilisation ${det.utilisation}`, args.source && `Source: ${args.source}`].filter(Boolean).join(" · ");
      return { primary, secondary, searchText: `${primary} ${secondary}` };
    }

    case "record_security": {
      const desc = str(args.description || det.description);
      const primary = desc ? `${trunc(desc)} — ${money(args.value)}` : "Security valuation recorded";
      const secondary = [args.valuation_basis, args.valuation_date].filter(Boolean).join(" · ");
      return { primary, secondary, searchText: `${primary} ${secondary}` };
    }

    case "calculate_measures": {
      if (isCall) return { primary: "Calculating financial ratios & credit measures", searchText: "calculate measures" };
      const measures = (det.measures ?? det.measures_detail ?? {}) as Rec;
      const entries = Object.entries(measures).slice(0, 4).map(([k, v]) =>
        `${label(k)}: ${typeof v === "object" && v !== null ? str((v as Rec).display) : str(v)}`);
      const primary = entries.length ? entries.join(" · ") : "Financial measures calculated";
      return { primary, searchText: primary };
    }

    case "reconcile_financials": {
      if (isCall) return { primary: "Reconciling figures across financial statements & documents", searchText: "reconcile financials" };
      const items = Array.isArray(det.items) ? det.items : Array.isArray(det.differences) ? det.differences : [];
      const primary = items.length === 0 ? "All financial figures reconciled cleanly" : `${items.length} reconciliation item${items.length === 1 ? "" : "s"} identified`;
      return { primary, tags: items.length > 0 ? [{ text: `${items.length} diffs`, color: "warning" }] : [{ text: "Reconciled", color: "success", variant: "outlined" }], searchText: primary };
    }

    case "financial_quality_flags": {
      if (isCall) return { primary: "Checking financial data quality flags", searchText: "financial quality flags" };
      const flags = Array.isArray(det.flags) ? det.flags : [];
      const primary = flags.length === 0 ? "No data quality flags" : `${flags.length} flag${flags.length === 1 ? "" : "s"}: ${flags.map((f: Rec) => f.flag || f).slice(0, 3).join(", ")}`;
      return { primary, searchText: primary };
    }

    case "credit_reference_lookup": {
      if (isCall) return { primary: "Querying public credit reference indicators", searchText: "credit reference lookup" };
      const band = str(det.risk_band);
      const primary = band ? `Credit risk band: ${label(band)}` : "Credit reference lookup completed";
      const secondary = [
        det.provider && str(det.provider),
        det.accounts_overdue != null && `Accounts overdue: ${det.accounts_overdue ? "Yes" : "No"}`,
        det.charges_outstanding != null && `Outstanding charges: ${det.charges_outstanding}`,
      ].filter(Boolean).join(" · ");
      const tags: Tag[] = band ? [{ text: label(band), color: band === "low_public_risk" ? "success" : band === "elevated_public_risk" ? "warning" : "error" }] : [];
      return { primary, secondary, tags, searchText: `${primary} ${secondary}` };
    }

    case "save_template_section": {
      const sec = str(args.section || det.section);
      const refs = Array.isArray(args.evidence_refs) ? args.evidence_refs.length : (Array.isArray(det.evidence) ? det.evidence.length : null);
      const primary = isCall
        ? `Drafting section: ${nice(sec || "narrative")}`
        : `Saved ${nice(sec || "narrative")}${det.version ? ` (version ${det.version})` : ""}`;
      const warn = det.warning ? plain(str(det.warning)) : "";
      const secondary = [refs != null && `${refs} evidence citation${refs === 1 ? "" : "s"}`, warn].filter(Boolean).join(" · ") || undefined;
      return { primary, secondary, searchText: `${primary} ${secondary ?? ""}` };
    }

    case "review_drafts": {
      if (isCall) return { primary: "Reviewing drafted pack sections for evidence & policy compliance", searchText: "review drafts" };
      const findings = Array.isArray(det.findings) ? det.findings : [];
      const primary = findings.length === 0 ? "All narrative drafts passed review" : `${findings.length} review finding${findings.length === 1 ? "" : "s"} raised`;
      const secondary = findings.length > 0
        ? trunc(findings.map((f: Rec) => `${nice(f.section)}: ${plain(str(f.issue))}`).join("; "))
        : undefined;
      return { primary, secondary, tags: findings.length > 0 ? [{ text: `${findings.length} findings`, color: "warning" }] : [{ text: "Passed", color: "success", variant: "outlined" }], searchText: `${primary} ${secondary ?? ""}` };
    }

    case "list_case_documents": {
      if (isCall) return { primary: "Listing uploaded case documents", searchText: "list case documents" };
      const docsList = Array.isArray(det.documents) ? det.documents : [];
      const names = docsList.map((x: Rec) => x.filename || docName(x.doc_id, docs)).filter(Boolean);
      const primary = docsList.length ? `${docsList.length} document${docsList.length === 1 ? "" : "s"}: ${names.join(", ")}` : "No documents attached";
      return { primary, searchText: primary };
    }

    case "document_outline":
    case "find_in_document":
    case "read_pages":
    case "read_table":
    case "read_document":
    case "verify_total": {
      const doc = docName(args.doc_id || det.doc_id, docs, det.filename || args.filename);
      if (tool === "document_outline") {
        if (isCall) return { primary: `Inspecting ${doc}`, searchText: `inspecting ${doc}` };
        const kind = fileKindLabel(det.kind);
        const pages = typeof det.pages === "number" ? `${det.pages} page${det.pages === 1 ? "" : "s"}` : "";
        const tables = Array.isArray(det.tables) && det.tables.length > 0 ? `${det.tables.length} table${det.tables.length === 1 ? "" : "s"}` : "";
        const meta = [kind, pages, tables].filter(Boolean).join(", ");
        const primary = `Inspected ${doc}${meta ? ` (${meta})` : ""}`;
        return { primary, searchText: primary };
      }
      if (tool === "read_document") {
        if (isCall) return { primary: `Reading ${doc}`, searchText: `reading ${doc}` };
        const primary = `Read ${doc}`;
        const secondary = det.truncated === true ? "Long document — read in parts" : undefined;
        return { primary, secondary, searchText: `${primary} ${secondary ?? ""}` };
      }
      if (tool === "find_in_document") {
        const qText = str(args.query || det.query);
        const matches = Array.isArray(det.matches) ? det.matches.length : (typeof det.count === "number" ? det.count : 0);
        const primary = isCall
          ? `Searching "${qText}" in ${doc}`
          : `${matches} match${matches === 1 ? "" : "es"} in ${doc}`;
        return { primary, searchText: primary };
      }
      if (tool === "read_pages") {
        const range = args.last_page && args.last_page !== args.first_page ? `pages ${args.first_page}–${args.last_page}` : `page ${args.first_page ?? ""}`.trim();
        const primary = isCall
          ? `Reading ${range} of ${doc}`
          : `Read ${range || "pages"}${doc !== "document" ? ` of ${doc}` : ""}`;
        return { primary, searchText: primary };
      }
      if (tool === "read_table") {
        const tbl = tableLabel(args.table_id ?? det.table_id);
        const rowCount = Array.isArray(det.rows) ? det.rows.length : null;
        const primary = isCall
          ? `Reading ${tbl} in ${doc}`
          : `Read ${tbl}${doc !== "document" ? ` in ${doc}` : ""}${rowCount != null ? ` (${rowCount} row${rowCount === 1 ? "" : "s"})` : ""}`;
        return { primary, searchText: primary };
      }
      // verify_total
      const tbl = tableLabel(args.table_id ?? det.table_id);
      if (isCall) {
        const primary = `Checking total in ${tbl} of ${doc}`;
        return { primary, searchText: primary };
      }
      const okTotal = det.matches === true || det.agrees === true;
      const badTotal = det.matches === false || det.agrees === false;
      const primary = okTotal
        ? `Total in ${tbl} agreed${doc !== "document" ? ` (${doc})` : ""}`
        : badTotal
          ? `Total in ${tbl} did not agree${doc !== "document" ? ` (${doc})` : ""}`
          : `Checked total in ${tbl}${doc !== "document" ? ` (${doc})` : ""}`;
      const tags: Tag[] = okTotal ? [{ text: "Agreed", color: "success", variant: "outlined" }] : badTotal ? [{ text: "Mismatch", color: "warning" }] : [];
      return { primary, tags, searchText: primary };
    }

    case "assess_staleness": {
      const cls = nice(args.info_class || det.info_class || "information");
      if (isCall) {
        const primary = `Checking whether ${cls.toLowerCase()} (dated ${args.information_date || "unknown"}) is up to date`;
        return { primary, searchText: primary };
      }
      const stWord = str(det.freshness || det.status || "checked");
      const primary = `${cls} — ${nice(stWord)}${det.age_days != null ? ` (${det.age_days} days old)` : ""}`;
      const tags: Tag[] = det.stale === true ? [{ text: "Out of date", color: "warning" }] : det.stale === false ? [{ text: "Up to date", color: "success", variant: "outlined" }] : [];
      return { primary, tags, searchText: primary };
    }

    case "lookup_held_data": {
      if (isCall) return { primary: "Checking existing records held on file", searchText: "held records" };
      const primary = det.found === false ? "No prior records held on file" : "Checked existing records held on file";
      return { primary, searchText: primary };
    }

    case "list_credit_queries": {
      if (isCall) return { primary: "Checking credit queries on this case", searchText: "credit queries" };
      const qs = Array.isArray(det.queries) ? det.queries : [];
      const primary = qs.length === 0 ? "No credit queries" : `${qs.length} credit quer${qs.length === 1 ? "y" : "ies"}`;
      return { primary, searchText: primary };
    }

    case "list_info_gaps": {
      if (isCall) return { primary: "Checking for missing information", searchText: "information gaps" };
      const gaps = Array.isArray(det.gaps) ? det.gaps : [];
      const primary = gaps.length === 0 ? "No information gaps found" : `${gaps.length} information gap${gaps.length === 1 ? "" : "s"} identified`;
      return { primary, searchText: primary };
    }

    case "initiate_handoffs": {
      if (isCall) return { primary: "Starting post-approval handoffs", searchText: "post approval handoffs" };
      const hs = Array.isArray(det.handoffs) ? det.handoffs : [];
      const primary = hs.length ? `Started ${hs.length} post-approval handoff${hs.length === 1 ? "" : "s"}` : "Post-approval handoffs initiated";
      return { primary, searchText: primary };
    }

    case "check_case_closure": {
      if (isCall) return { primary: "Checking whether the case can be closed", searchText: "case closure" };
      const primary = det.ready ? "Case is ready to close" : "Case cannot be closed yet";
      return { primary, tags: [{ text: det.ready ? "Ready" : "Open", color: det.ready ? "success" : "warning", variant: "outlined" }], searchText: primary };
    }

    case "next_review_date": {
      if (isCall) return { primary: "Calculating next review date", searchText: "next review date" };
      const primary = det.next_review_date ? `Next review due ${det.next_review_date}` : "Next review date calculated";
      return { primary, searchText: primary };
    }

    case "record_info_request": {
      const primary = args.item ? `Requested: ${trunc(plain(str(args.item)))}` : "Information request recorded";
      const secondary = [args.recipient && `To: ${args.recipient}`, args.due_date && `Due: ${args.due_date}`].filter(Boolean).join(" · ");
      return { primary, secondary, searchText: `${primary} ${secondary}` };
    }

    case "record_note": {
      const primary = args.text ? trunc(plain(str(args.text))) : "Case note recorded";
      return { primary, searchText: primary };
    }

    default: {
      const kv = compactKv(src, [], parties, docs);
      return {
        primary: kv || (isCall ? "Started" : "Completed"),
        searchText: kv,
      };
    }
  }
}

function summarizeEvent(e: AuditEvent, parties: Map<string, Party>, docs: Map<string, string>): EventSummary {
  const det = (e.detail ?? {}) as Rec;
  const args = (e.args ?? {}) as Rec;

  if (e.action === "tool_called" || e.action === "tool_result") {
    return summarizeToolEvent(e, parties, docs);
  }

  if (e.action === "agent_complete") {
    const snap = det.snapshot_id != null ? `Snapshot #${det.snapshot_id}` : "";
    const primary = `${agentName(e.actor)} finished`;
    return { primary, secondary: snap || undefined, searchText: `${primary} ${snap}` };
  }

  if (e.action === "human_decision") {
    const lbl = plain(str(det.label)) || "Human decision recorded";
    const extra: string[] = [];
    if (args.credit_outcome) extra.push(`Outcome: ${args.credit_outcome}`);
    if (args.cra?.outcome) extra.push(`CRA: ${args.cra.outcome}`);
    if (args.pricing_authorised_by) extra.push(`Pricing authorised`);
    if (args.submission_authorised_by) extra.push(`Submission authorised`);
    const secondary = extra.join(" · ") || undefined;
    return { primary: lbl, secondary, tags: [{ text: "Decision", color: "primary", variant: "outlined" }], searchText: `${lbl} ${secondary ?? ""}` };
  }

  if (e.action === "credit_query_raised") {
    const primary = `Query #${det.query_id ?? "?"}: ${trunc(str(det.text))}`;
    const secondary = det.owner ? `Assigned to ${det.owner}` : undefined;
    return { primary, secondary, tags: [{ text: "Credit query", color: "warning" }], searchText: `${primary} ${secondary ?? ""}` };
  }

  if (e.action === "credit_query_resolved") {
    const primary = `Query #${det.query_id ?? "?"} resolved: ${trunc(str(det.resolution))}`;
    const secondary = det.pack_changed ? `New pack version v${det.pack_version ?? "?"} created` : "No pack change";
    return { primary, secondary, tags: [{ text: "Resolved", color: "success" }], searchText: `${primary} ${secondary}` };
  }

  if (e.action === "run_started" || e.action === "run_finished" || e.action === "run_failed") {
    const wf = str(det.workflow) || "workflow";
    const primary = e.action === "run_started"
      ? `Started ${label(wf)} workflow`
      : e.action === "run_finished"
        ? `Completed ${label(wf)} workflow`
        : `${label(wf)} workflow failed`;
    const secondary = str(det.error || det.reason) || (det.run_id ? `Run ${str(det.run_id).slice(0, 8)}` : undefined);
    const color = e.action === "run_failed" ? "error" : e.action === "run_finished" ? "success" : "info";
    return { primary, secondary, tags: [{ text: label(wf), color, variant: "outlined" }], searchText: `${primary} ${secondary ?? ""}` };
  }

  if (e.action === "awaiting_humans") {
    const gate = str(det.gate_status);
    const pending = Array.isArray(det.pending_human) ? det.pending_human : [];
    const primary = pending.length ? `Waiting on: ${pending.join(", ")}` : "Paused for human review / actions";
    const tags: Tag[] = gate ? [{ text: GATE[gate] ?? gate, color: resultColor(gate) }] : [];
    return { primary, tags, searchText: `${primary} ${gate}` };
  }

  if (e.action === "submission_gate" || e.action === "submission_blocked") {
    const gaps = Array.isArray(det.gaps) ? det.gaps : [];
    const primary = e.action === "submission_blocked"
      ? (gaps.length ? `Blocked: ${trunc(gaps.map((g: unknown) => plain(String(g))).join("; "))}` : "Submission blocked by gate")
      : `Submission gate ${det.result ?? ""} · ${det.authorised ? "authorised" : "not yet authorised"}`;
    const tags: Tag[] = [{ text: e.action === "submission_blocked" ? "Blocked" : str(det.result || "Gate"), color: e.action === "submission_blocked" ? "error" : resultColor(str(det.result)) }];
    return { primary, tags, searchText: `${primary} ${gaps.join(" ")}` };
  }

  if (e.action === "screening_reused") {
    const rawItems = Array.isArray(det.items) ? det.items.map(String) : [];
    const checkSet = new Set<string>();
    const partySet = new Set<string>();
    for (const item of rawItems) {
      const [pid, chk] = item.split("/");
      if (pid) partySet.add(pid);
      if (chk) checkSet.add(nice(chk));
    }
    const checksText = checkSet.size ? Array.from(checkSet).join(", ") : "screening checks";
    const entityParty = partySet.has("P-0") ? parties.get("P-0")?.name : undefined;
    const peopleCount = Array.from(partySet).filter((id) => id !== "P-0").length;
    let whoText = `${partySet.size} part${partySet.size === 1 ? "y" : "ies"}`;
    if (entityParty && peopleCount > 0) {
      whoText = `${partySet.size} parties (${entityParty} and ${peopleCount} director${peopleCount === 1 ? "" : "s"})`;
    } else if (entityParty) {
      whoText = entityParty;
    } else if (peopleCount > 0) {
      whoText = `${peopleCount} director${peopleCount === 1 ? "" : "s"}`;
    }
    const src = str(det.source);
    const primary = `Reused ${checksText} for ${whoText}${src ? ` from ${src}` : ""}`;
    const tags: Tag[] = [{ text: "Reused", color: "success" }];
    if (src) tags.push({ text: src, color: "default", variant: "outlined" });
    return { primary, tags, searchText: `${primary} ${rawItems.join(" ")}` };
  }

  if (e.action === "registry_finalized") {
    const act = str(det.action).toUpperCase();
    const src = str(det.source);
    const discs = typeof det.discrepancies === "number" ? det.discrepancies : null;
    const scopes = Array.isArray(det.scopes) ? det.scopes.map(String) : [];
    const primary = act === "REUSE"
      ? `Reused approved company & director record${src ? ` from ${src}` : ""} (Companies House skipped)`
      : act === "TARGETED"
        ? `Targeted Companies House refresh (${scopes.join(", ") || "officers"})${src ? ` against ${src}` : ""}`
        : "Full Companies House verification completed";
    const secondary = discs !== null
      ? (discs === 0 ? "No discrepancies found" : `${discs} discrepanc${discs === 1 ? "y" : "ies"} found`)
      : (str(det.reason) || undefined);
    const tagText = act === "REUSE" ? "Reused" : act === "TARGETED" ? "Targeted refresh" : "Full lookup";
    const tagColor: Tag["color"] = act === "REUSE" ? "success" : act === "TARGETED" ? "info" : "default";
    return { primary, secondary, tags: [{ text: tagText, color: tagColor }], searchText: `${primary} ${secondary ?? ""}` };
  }

  if (e.action === "dt1_decisions") {
    const acts = (det.activities ?? {}) as Record<string, Rec>;
    const vals = Object.values(acts);
    const reused = vals.filter((v) => v?.decision === "REUSE" || v?.decision === "CONFIRMED").length;
    const fresh = vals.filter((v) => v?.decision === "PERFORM" || v?.decision === "REFRESH").length;
    const src = str(det.source?.case_id || det.held_source);
    const primary = reused > 0
      ? `Evaluated reuse rules: ${reused} reused, ${fresh} new${src ? ` (from ${src})` : ""}`
      : src
        ? `Reuse evaluation paused pending open items (prior case ${src})`
        : `Evaluated requirements: ${fresh} new check${fresh === 1 ? "" : "s"} required`;
    return { primary, tags: [{ text: "DT-1 rules", color: reused > 0 ? "success" : "info", variant: "outlined" }], searchText: primary };
  }

  if (e.action === "request_captured") {
    const primary = `Captured dealer request text (${det.chars ?? 0} characters)`;
    return { primary, searchText: primary };
  }

  if (e.action === "access_denied" || e.action === "process_failure") {
    const primary = plain(str(det.reason)) || "Action refused";
    const secondary = det.action ? `Attempted: ${label(str(det.action))}` : undefined;
    return { primary, secondary, tags: [{ text: label(e.action), color: "error" }], searchText: `${primary} ${secondary ?? ""}` };
  }

  if (Array.isArray(det.merged_keys)) {
    const primary = `Merged parallel outputs: ${det.merged_keys.map((k: string) => label(k)).join(", ")}`;
    return { primary, searchText: primary };
  }

  const fallback = plain(str(det.label) || str(det.reason)) || compactKv(det, [], parties, docs) || compactKv(args, [], parties, docs);
  return { primary: fallback || "—", searchText: fallback };
}

function actionChipColor(e: AuditEvent): Tag["color"] {
  if (e.action === "access_denied" || e.action === "process_failure" || e.action === "run_failed" || e.action === "submission_blocked") return "error";
  if (e.action === "human_decision" || e.action === "credit_query_resolved") return "primary";
  if (e.action === "agent_complete" || e.action === "run_finished" || e.action === "screening_reused") return "success";
  if (e.action === "registry_finalized" || e.action === "dt1_decisions") return "info";
  if (e.action === "tool_result") return resultColor(e.result_status);
  if (e.action === "awaiting_humans" || e.action === "credit_query_raised") return "warning";
  return "default";
}

function isIssueEvent(e: AuditEvent): boolean {
  const s = (e.result_status || "").toLowerCase();
  return (
    ["error", "blocked", "potential_match", "true_match", "idv_failed", "not_found", "unavailable", "blocked_unresolved_name"].includes(s) ||
    ["access_denied", "process_failure", "run_failed", "submission_blocked"].includes(e.action)
  );
}

function formatWhen(isoStr: string): { date: string; time: string } {
  const clean = isoStr.slice(0, 19);
  const [date = "", time = ""] = clean.split("T");
  return { date, time };
}

export default function AuditTab({ d }: Props) {
  const isLiveRun = ["running", "waiting"].includes(d.status.state);
  const [filter, setFilter] = useState("");
  const [actorFilter, setActorFilter] = useState<ActorFilter>("all");
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});
  const [workflowOpen, setWorkflowOpen] = useState(false);
  const q = useQuery({
    queryKey: ["audit", d.sid],
    queryFn: () => api.audit(d.sid),
    refetchInterval: isLiveRun ? (workflowOpen ? 2000 : 3000) : false,
  });

  const partiesMap = useMemo(() => {
    const m = new Map<string, Party>();
    for (const p of d.parties ?? []) m.set(p.party_id, p);
    return m;
  }, [d.parties]);

  const docsMap = useMemo(() => {
    const m = new Map<string, string>();
    for (const doc of (d.state?.documents ?? []) as Rec[]) {
      if (doc?.doc_id && doc?.filename) m.set(String(doc.doc_id), String(doc.filename));
    }
    for (const e of q.data?.events ?? []) {
      const det = (e.detail ?? {}) as Rec;
      if (det.doc_id && det.filename) m.set(String(det.doc_id), String(det.filename));
      if (Array.isArray(det.documents)) {
        for (const doc of det.documents as Rec[]) {
          if (doc?.doc_id && doc?.filename) m.set(String(doc.doc_id), String(doc.filename));
        }
      }
    }
    return m;
  }, [d.state?.documents, q.data?.events]);

  const enriched = useMemo(() => {
    return (q.data?.events ?? []).map((e) => ({
      event: e,
      summary: summarizeEvent(e, partiesMap, docsMap),
      issue: isIssueEvent(e),
    }));
  }, [q.data?.events, partiesMap, docsMap]);

  const counts = useMemo(() => {
    let human = 0, agent = 0, system = 0, issues = 0;
    for (const r of enriched) {
      if (r.event.actor_type === "human") human++;
      else if (r.event.actor_type === "agent") agent++;
      else if (r.event.actor_type === "system") system++;
      if (r.issue) issues++;
    }
    return { all: enriched.length, human, agent, system, issues };
  }, [enriched]);

  const rows = useMemo(() => {
    const needle = filter.trim().toLowerCase();
    return enriched.filter(({ event: e, summary, issue }) => {
      if (actorFilter === "issues" && !issue) return false;
      if (actorFilter !== "all" && actorFilter !== "issues" && e.actor_type !== actorFilter) return false;
      if (!needle) return true;
      const hay = `${e.seq} ${e.actor_type} ${e.actor} ${agentName(e.actor)} ${e.action} ${actionName(e.action)} ${e.tool ?? ""} ${e.tool ? toolName(e.tool) : ""} ${e.result_status ?? ""} ${summary.searchText} ${JSON.stringify(e.args ?? {})} ${JSON.stringify(e.detail ?? {})}`.toLowerCase();
      return hay.includes(needle);
    });
  }, [enriched, filter, actorFilter]);

  const toggleRow = (seq: number) => setExpanded((prev) => ({ ...prev, [seq]: !prev[seq] }));

  return (
    <Section
      title="Audit trail"
      sub="Append-only and hash-chained; the database refuses edits and deletes"
      action={(
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
          <Tooltip title="Open live visual workflow & baseline comparison">
            <Button
              size="small"
              variant="outlined"
              startIcon={<AccountTreeIcon fontSize="small" />}
              onClick={() => setWorkflowOpen(true)}
            >
              Workflow view
            </Button>
          </Tooltip>
          {q.data && (
            <Chip
              size="small"
              color={q.data.chain.ok ? "success" : "error"}
              label={`${q.data.chain.events} events · chain ${q.data.chain.ok ? "intact" : `BROKEN at #${q.data.chain.broken_at}`}`}
            />
          )}
        </Stack>
      )}
    >
      {q.isLoading && <LinearProgress sx={{ mb: 1.5 }} />}

      <Stack
        direction={{ xs: "column", md: "row" }}
        spacing={1.5}
        alignItems={{ xs: "stretch", md: "center" }}
        justifyContent="space-between"
        sx={{ mb: 2 }}
      >
        <TextField
          size="small"
          placeholder="Search person, agent, action, tool, or case details…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          sx={{ width: { xs: "100%", md: 400 } }}
          slotProps={{
            input: {
              startAdornment: (
                <InputAdornment position="start">
                  <SearchIcon fontSize="small" color="action" />
                </InputAdornment>
              ),
            },
          }}
        />
        <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
          {([
            ["all", `All (${counts.all})`],
            ["human", `Human (${counts.human})`],
            ["agent", `Agent (${counts.agent})`],
            ["system", `System (${counts.system})`],
            ["issues", `Issues & holds (${counts.issues})`],
          ] as [ActorFilter, string][]).map(([key, text]) => (
            <Chip
              key={key}
              size="small"
              label={text}
              clickable
              color={actorFilter === key ? (key === "issues" ? "warning" : "primary") : "default"}
              variant={actorFilter === key ? "filled" : "outlined"}
              onClick={() => setActorFilter(key)}
            />
          ))}
        </Stack>
      </Stack>

      {!q.isLoading && rows.length === 0 ? (
        <Empty>No audit events match the current filter.</Empty>
      ) : (
        <TableContainer
          sx={{
            maxHeight: 660,
            border: 1,
            borderColor: "divider",
            borderRadius: 1.5,
            overflowX: "auto",
          }}
        >
          <Table size="small" stickyHeader sx={{ minWidth: 880, tableLayout: "auto" }}>
            <TableHead>
              <TableRow>
                <TableCell sx={{ width: 52, textAlign: "right", bgcolor: "background.paper", py: 1.25 }}>#</TableCell>
                <TableCell sx={{ width: 138, whiteSpace: "nowrap", bgcolor: "background.paper", py: 1.25 }}>When (UTC)</TableCell>
                <TableCell sx={{ width: 210, bgcolor: "background.paper", py: 1.25 }}>Who</TableCell>
                <TableCell sx={{ width: 245, bgcolor: "background.paper", py: 1.25 }}>What</TableCell>
                <TableCell sx={{ bgcolor: "background.paper", py: 1.25 }}>Case Details</TableCell>
                <TableCell sx={{ width: 44, bgcolor: "background.paper", py: 1.25 }} />
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map(({ event: e, summary }) => {
                const { date, time } = formatWhen(e.at);
                const hasPayload = Boolean(
                  (e.args && Object.keys(e.args).length > 0) ||
                  (e.detail && Object.keys(e.detail).length > 0)
                );
                const isOpen = !!expanded[e.seq];
                const whatColor = actionChipColor(e);

                return (
                  <Fragment key={e.seq}>
                    <TableRow
                      hover
                      sx={{
                        verticalAlign: "top",
                        "& > td": { py: 1.25, borderBottom: isOpen ? 0 : undefined },
                        "&:nth-of-type(4n+3)": { bgcolor: "action.hover" },
                      }}
                    >
                      <TableCell sx={{ textAlign: "right", fontVariantNumeric: "tabular-nums", color: "text.secondary", fontWeight: 500 }}>
                        {e.seq}
                      </TableCell>

                      <TableCell sx={{ whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" }}>
                        <Typography variant="body2" sx={{ lineHeight: 1.35, fontWeight: 500 }}>{time}</Typography>
                        <Typography variant="caption" color="text.secondary" sx={{ display: "block", lineHeight: 1.2 }}>{date}</Typography>
                      </TableCell>

                      <TableCell>
                        <Stack spacing={0.5} alignItems="flex-start">
                          <Chip
                            size="small"
                            variant="outlined"
                            color={e.actor_type === "human" ? "primary" : e.actor_type === "system" ? "secondary" : "default"}
                            label={e.actor_type}
                            sx={{ height: 20, fontSize: 11 }}
                          />
                          <Typography variant="body2" sx={{ wordBreak: "break-word", lineHeight: 1.3 }}>
                            {e.actor_type === "agent" ? agentName(e.actor) : e.actor}
                          </Typography>
                        </Stack>
                      </TableCell>

                      <TableCell>
                        <Stack spacing={0.5} alignItems="flex-start">
                          <Stack direction="row" spacing={0.5} alignItems="center" flexWrap="wrap" useFlexGap>
                            <Chip
                              size="small"
                              color={whatColor}
                              variant={e.action === "tool_called" ? "outlined" : "filled"}
                              label={e.result_status ? `${actionName(e.action)} · ${nice(e.result_status)}` : actionName(e.action)}
                              sx={{ height: 22, fontSize: 11.5 }}
                            />
                          </Stack>
                          {e.tool && (
                            <Typography
                              variant="caption"
                              color="text.secondary"
                              sx={{ wordBreak: "break-word" }}
                            >
                              {toolName(e.tool)}
                            </Typography>
                          )}
                        </Stack>
                      </TableCell>

                      <TableCell sx={{ minWidth: 280 }}>
                        <Stack spacing={0.5}>
                          {summary.tags && summary.tags.length > 0 && (
                            <Stack direction="row" spacing={0.5} flexWrap="wrap" useFlexGap>
                              {summary.tags.map((t, idx) => (
                                <Chip
                                  key={idx}
                                  size="small"
                                  color={t.color ?? "default"}
                                  variant={t.variant ?? "filled"}
                                  label={t.text}
                                  sx={{ height: 21, fontSize: 11.5 }}
                                />
                              ))}
                            </Stack>
                          )}
                          {summary.primary && (
                            <Typography variant="body2" sx={{ lineHeight: 1.4, wordBreak: "break-word" }}>
                              {summary.primary}
                            </Typography>
                          )}
                          {summary.secondary && (
                            <Typography variant="caption" color="text.secondary" sx={{ lineHeight: 1.35, wordBreak: "break-word" }}>
                              {summary.secondary}
                            </Typography>
                          )}
                        </Stack>
                      </TableCell>

                      <TableCell align="right" sx={{ pr: 1 }}>
                        {hasPayload && (
                          <Tooltip title={isOpen ? "Hide raw payload" : "Inspect raw payload"}>
                            <IconButton size="small" onClick={() => toggleRow(e.seq)} aria-label="Toggle raw payload">
                              {isOpen ? <KeyboardArrowDownIcon fontSize="small" /> : <KeyboardArrowRightIcon fontSize="small" />}
                            </IconButton>
                          </Tooltip>
                        )}
                      </TableCell>
                    </TableRow>

                    {hasPayload && (
                      <TableRow>
                        <TableCell colSpan={6} sx={{ py: 0, bgcolor: "action.hover" }}>
                          <Collapse in={isOpen} timeout="auto" unmountOnExit>
                            <Box sx={{ p: 1.5, display: "grid", gap: 1.25, gridTemplateColumns: { xs: "1fr", md: e.args && e.detail ? "1fr 1fr" : "1fr" } }}>
                              {e.args && Object.keys(e.args).length > 0 && (
                                <PayloadBox title="Input arguments" data={e.args} />
                              )}
                              {e.detail && Object.keys(e.detail).length > 0 && (
                                <PayloadBox title="Event output / detail" data={e.detail} />
                              )}
                            </Box>
                          </Collapse>
                        </TableCell>
                      </TableRow>
                    )}
                  </Fragment>
                );
              })}
            </TableBody>
          </Table>
        </TableContainer>
      )}
      {workflowOpen && (
        <AuditWorkflowModal
          open={workflowOpen}
          onClose={() => setWorkflowOpen(false)}
          d={d}
          events={q.data?.events ?? []}
        />
      )}
    </Section>
  );
}

function PayloadBox({ title, data }: { title: string; data: unknown }): ReactNode {
  return (
    <Box sx={{ border: 1, borderColor: "divider", borderRadius: 1, bgcolor: "background.paper", p: 1 }}>
      <Typography variant="caption" fontWeight={600} color="text.secondary" display="block" sx={{ mb: 0.5 }}>
        {title}
      </Typography>
      <Box
        component="pre"
        sx={{
          m: 0,
          fontSize: 11.5,
          lineHeight: 1.45,
          maxHeight: 240,
          overflow: "auto",
          fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
          whiteSpace: "pre-wrap",
          wordBreak: "break-word",
        }}
      >
        {JSON.stringify(data, null, 2)}
      </Box>
    </Box>
  );
}

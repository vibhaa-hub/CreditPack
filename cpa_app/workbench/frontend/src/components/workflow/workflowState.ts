import type { AuditEvent, CaseDetail, RegisterLine } from "../../api";
import { GATE, nice, toolName } from "../../words";
import { WORKFLOW_NODES, type WorkflowNodeDef } from "./workflowConfig";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Rec = Record<string, any>;

export type NodeStatus = "not_started" | "running" | "completed" | "waiting" | "blocked";

export type ToolChipState = {
  id: string;
  label: string;
  count: number;
  status: NodeStatus;
  lastAt?: string;
};

export type DerivedNodeState = {
  node: WorkflowNodeDef;
  status: NodeStatus;
  /** False when this node does not apply to this specific case (hidden in Live Execution). */
  visibleInLive: boolean;
  statusLabel: string;
  summary: string;
  detailLines: string[];
  tools: ToolChipState[];
  lastAt?: string;
  eventCount: number;
};

export type DerivedWorkflow = {
  nodesById: Map<string, DerivedNodeState>;
  activeAgentId: string | null;
  activeToolName: string | null;
  isRunning: boolean;
  completedCount: number;
  visibleCount: number;
  headline: string;
};

const ISSUE_RESULTS = new Set([
  "error",
  "blocked",
  "potential_match",
  "true_match",
  "idv_failed",
  "unavailable",
  "blocked_unresolved_name",
]);

function countOf<T>(arr: T[] | null | undefined, pred: (x: T) => boolean): [number, number] {
  const list = arr ?? [];
  return [list.filter(pred).length, list.length];
}

function deriveAgentTools(
  node: WorkflowNodeDef,
  agentEvents: AuditEvent[],
  isRunningCase: boolean,
  openToolByActor: Map<string, { tool: string; at: string }>,
): { chips: ToolChipState[]; hasIssue: boolean; activeTool: string | null } {
  const counts = new Map<string, number>();
  const statuses = new Map<string, NodeStatus>();
  const lastAtMap = new Map<string, string>();
  let hasIssue = false;

  for (const e of agentEvents) {
    if (!e.tool) continue;
    const t = e.tool;
    if (e.action === "tool_called") {
      counts.set(t, (counts.get(t) ?? 0) + 1);
      lastAtMap.set(t, e.at);
      if (!statuses.has(t)) statuses.set(t, "completed");
    } else if (e.action === "tool_result") {
      lastAtMap.set(t, e.at);
      const rs = (e.result_status || "").toLowerCase();
      if (ISSUE_RESULTS.has(rs)) {
        statuses.set(t, rs === "error" || rs === "blocked" || rs === "true_match" ? "blocked" : "waiting");
        hasIssue = true;
      } else if (statuses.get(t) !== "blocked") {
        statuses.set(t, "completed");
      }
    }
  }

  let activeTool: string | null = null;
  if (isRunningCase && node.agents) {
    for (const a of node.agents) {
      const open = openToolByActor.get(a);
      if (open) {
        activeTool = open.tool;
        statuses.set(open.tool, "running");
      }
    }
  }

  const knownTools = new Set<string>();
  const chips: ToolChipState[] = [];

  for (const grp of node.toolGroups ?? []) {
    let total = 0;
    let grpStatus: NodeStatus = "not_started";
    let grpLastAt: string | undefined;
    for (const t of grp.tools) {
      knownTools.add(t);
      total += counts.get(t) ?? 0;
      const st = statuses.get(t);
      if (st === "running") grpStatus = "running";
      else if (st === "blocked" && grpStatus !== "running") grpStatus = "blocked";
      else if (st === "waiting" && grpStatus !== "running" && grpStatus !== "blocked") grpStatus = "waiting";
      else if (st === "completed" && grpStatus === "not_started") grpStatus = "completed";
      const la = lastAtMap.get(t);
      if (la && (!grpLastAt || la > grpLastAt)) grpLastAt = la;
    }
    chips.push({ id: grp.id, label: grp.label, count: total, status: grpStatus, lastAt: grpLastAt });
  }

  // Dynamically include any unknown tool executed by this node's agents
  for (const [t, c] of counts.entries()) {
    if (knownTools.has(t)) continue;
    chips.push({
      id: `dyn_${t}`,
      label: toolName(t),
      count: c,
      status: statuses.get(t) ?? "completed",
      lastAt: lastAtMap.get(t),
    });
  }

  return { chips, hasIssue, activeTool };
}

export function deriveWorkflowState(d: CaseDetail, events: AuditEvent[]): DerivedWorkflow {
  const st = (d.state ?? {}) as Rec;
  const g = d.gate;
  const isRunning = ["running", "waiting"].includes(d.status.state);
  const doneAgents = new Set(d.status.agents_completed ?? []);

  const eventsByActor = new Map<string, AuditEvent[]>();
  const systemEventsByAction = new Map<string, AuditEvent[]>();
  const openToolByActor = new Map<string, { tool: string; at: string }>();
  const completedActors = new Set<string>(doneAgents);

  for (const e of events) {
    if (e.actor_type === "agent") {
      const list = eventsByActor.get(e.actor) ?? [];
      list.push(e);
      eventsByActor.set(e.actor, list);
      if (e.action === "tool_called" && e.tool) {
        openToolByActor.set(e.actor, { tool: e.tool, at: e.at });
      } else if (e.action === "tool_result") {
        openToolByActor.delete(e.actor);
      } else if (e.action === "agent_complete") {
        openToolByActor.delete(e.actor);
        completedActors.add(e.actor);
      }
    } else if (e.actor_type === "system") {
      const list = systemEventsByAction.get(e.action) ?? [];
      list.push(e);
      systemEventsByAction.set(e.action, list);
    }
  }

  // Determine active agent when a workflow is running
  let activeAgentId: string | null = null;
  let activeToolName: string | null = null;
  if (isRunning) {
    let latestAt = "";
    for (const [actor, info] of openToolByActor.entries()) {
      if (info.at >= latestAt) {
        latestAt = info.at;
        activeAgentId = actor;
        activeToolName = info.tool;
      }
    }
    if (!activeAgentId && d.status.waiting_on) {
      activeAgentId = d.status.waiting_on;
    }
    if (!activeAgentId) {
      for (let i = events.length - 1; i >= 0; i--) {
        const e = events[i];
        if (e.actor_type === "agent" && !completedActors.has(e.actor)) {
          activeAgentId = e.actor;
          break;
        }
      }
    }
    if (!activeAgentId) {
      const wf = d.status.workflow;
      const ordered = wf === "submission"
        ? ["pack_transmit_agent"]
        : wf === "post_approval"
          ? ["post_approval_agent"]
          : [
              "intake_classifier_agent",
              "entity_structure_agent",
              "document_ingestion_agent",
              "dd_sanctions_agent",
              "dd_identity_agent",
              "dd_adverse_media_agent",
              "dd_summary_agent",
              "bureau_external_agent",
              "gap_consolidator_agent",
              "pack_request_agent",
              "financial_analysis_agent",
              "nd_business_background_agent",
              "nd_management_assessment_agent",
              "nd_conduct_performance_agent",
              "nd_security_esg_agent",
              "nd_critic_agent",
              "pack_validation_agent",
            ];
      activeAgentId = ordered.find((a) => !completedActors.has(a)) ?? null;
    }
  }

  const register: RegisterLine[] = g?.check_register ?? [];
  const discrepancies: Rec[] = st.registry_discrepancies ?? [];
  const sections: Rec[] = Object.values(st.sections ?? {});
  const handoffs: Rec[] = st.handoffs ?? [];
  const conditions: Rec[] = st.conditions_status ?? [];
  const approved = ["approved", "approved with conditions"].includes(st.credit_outcome);
  const declined = st.credit_outcome === "declined";
  const docs: Rec[] = st.documents ?? [];

  const nodesById = new Map<string, DerivedNodeState>();

  for (const node of WORKFLOW_NODES) {
    const sysEvs = (node.systemActions ?? []).flatMap((act) => systemEventsByAction.get(act) ?? []);

    // --- Stage 1: Orchestrator Case Opened & Captured ---
    if (node.id === "orchestrator_capture") {
      const firstEv = sysEvs[0] ?? events[0];
      const summary = `${st.dealer_name || "New dealer case"} · ${docs.length} document${docs.length === 1 ? "" : "s"}`;
      const detailLines = [
        st.case_id ? `Case ID: ${st.case_id}` : "Case opened in workbench",
        d.owner ? `Owner: ${d.owner}` : "",
        sysEvs.some((e) => e.action === "request_captured") ? "Orchestrator captured request text into session state" : "",
        docs.length ? `Uploaded files: ${docs.map((x) => x.filename).filter(Boolean).join(", ")}` : "No documents uploaded yet",
      ].filter(Boolean);
      nodesById.set(node.id, {
        node,
        status: "completed",
        visibleInLive: true,
        statusLabel: "Captured",
        summary,
        detailLines,
        tools: [],
        lastAt: firstEv?.at,
        eventCount: sysEvs.length || 1,
      });
      continue;
    }

    // --- Human Review & Approval Nodes ---
    if (node.id === "human_discrepancy") {
      const [resolved, total] = countOf(discrepancies, (x) => Boolean(x.resolved_by || x.resolution));
      const visible = total > 0;
      const status: NodeStatus = !visible ? "not_started" : resolved === total ? "completed" : "waiting";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: visible,
        statusLabel: status === "completed" ? "Resolved" : `${total - resolved} open`,
        summary: total ? `${resolved} of ${total} resolved` : "No registry discrepancies",
        detailLines: discrepancies.slice(0, 6).map((x) =>
          `${x.field || "Mismatch"}: ${x.supplied ?? "missing"} vs ${x.registry ?? "missing"} (${x.resolved_by ? "resolved" : "open"})`),
        tools: [],
        eventCount: resolved,
      });
      continue;
    }

    if (node.id === "human_screening") {
      const openHits: Rec[] = st.hits_open ?? [];
      const disposedHits: Rec[] = st.hit_dispositions ?? [];
      const totalHits = openHits.length + disposedHits.length;
      const trueMatch = Boolean(st.case_halted) || openHits.some((h) => ["true_match", "confirmed_match"].includes(String(h.result || "").toLowerCase()));
      const visible = totalHits > 0;
      const status: NodeStatus = !visible
        ? "not_started"
        : trueMatch
          ? "blocked"
          : openHits.length > 0
            ? "waiting"
            : "completed";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: visible,
        statusLabel: status === "blocked" ? "Confirmed match" : status === "waiting" ? `${openHits.length} to review` : "Dispositioned",
        summary: visible
          ? `${disposedHits.length} of ${totalHits} hit${totalHits === 1 ? "" : "s"} dispositioned`
          : "No screening hits",
        detailLines: [
          ...openHits.slice(0, 4).map((h) => `${h.party_name || h.party_id} · ${nice(h.check)} — awaiting review`),
          ...disposedHits.slice(0, 4).map((h) => `${h.party_name || h.party_id} · ${nice(h.check)} — ${nice(h.disposition || "dispositioned")}`),
        ],
        tools: [],
        eventCount: totalHits,
      });
      continue;
    }

    if (node.id === "human_manual_checks") {
      const manualLines = register.filter((r) => r.manual || ["kyc", "aml", "idv"].includes((r.check || "").toLowerCase()));
      const [doneM, totalM] = countOf(manualLines, (r) => r.status === "complete");
      const visible = totalM > 0;
      const status: NodeStatus = !visible ? "not_started" : doneM === totalM ? "completed" : "waiting";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: visible,
        statusLabel: status === "completed" ? "Complete" : `${totalM - doneM} open`,
        summary: totalM ? `${doneM} of ${totalM} checks complete` : "No manual checks required",
        detailLines: manualLines.slice(0, 6).map((r) => `${r.party} · ${nice(r.check)} — ${nice(r.status)}`),
        tools: [],
        eventCount: doneM,
      });
      continue;
    }

    if (node.id === "human_narrative") {
      const [rev, tot] = countOf(sections, (s) => Boolean(s.reviewed));
      const visible = tot > 0;
      const status: NodeStatus = !visible ? "not_started" : rev === tot ? "completed" : "waiting";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: visible,
        statusLabel: status === "completed" ? "Accepted" : `${tot - rev} to review`,
        summary: tot ? `${rev} of ${tot} sections accepted` : "No sections drafted yet",
        detailLines: Object.entries((st.sections ?? {}) as Record<string, Rec>).map(([k, s]) =>
          `${nice(k)} — ${s?.reviewed ? "accepted" : "draft awaiting review"}`),
        tools: [],
        eventCount: rev,
      });
      continue;
    }

    if (node.id === "human_pricing") {
      const reqDecision = st.applicability?.activities?.request?.decision;
      const confirmed = reqDecision === "CONFIRMED" || Boolean(st.terms_confirmation?.by);
      const confirmNeeded = reqDecision === "CONFIRM";
      const hasReq = Boolean(st.lending_request);
      const auth = Boolean(st.pricing_authorised_by) || confirmed;
      const status: NodeStatus = auth ? "completed" : (hasReq || confirmNeeded) ? "waiting" : "not_started";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: true,
        statusLabel: confirmed ? "Terms confirmed" : auth ? "Authorised" : confirmNeeded ? "Confirm terms" : hasReq ? "Awaiting approval" : "Pending",
        summary: confirmed
          ? `Confirmed by ${st.terms_confirmation?.by || d.owner || "case owner"}`
          : auth
            ? `Authorised by ${st.pricing_authorised_by}`
            : confirmNeeded
              ? "Owner to confirm unchanged terms"
              : hasReq
                ? "Waiting on Pricing Authority"
                : "After lending request",
        detailLines: [
          st.lending_request?.facility_type ? `Facility: ${nice(st.lending_request.facility_type)}` : "",
          confirmed ? `Unchanged terms confirmed (${st.terms_confirmation?.source || ""})` : "",
          st.pricing_authorised_by ? `Authorised by: ${st.pricing_authorised_by}` : "",
        ].filter(Boolean),
        tools: [],
        eventCount: auth ? 1 : 0,
      });
      continue;
    }

    if (node.id === "human_submission_auth") {
      const auth = Boolean(st.submission_authorised_by || st.submitted);
      const ready = Boolean(g?.submission_may_be_authorised);
      const blocked = Boolean(g && g.result === "BLOCK" && !auth);
      const status: NodeStatus = auth ? "completed" : ready ? "waiting" : blocked ? "blocked" : "not_started";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: true,
        statusLabel: auth ? "Authorised" : ready ? "Ready" : blocked ? "Gate blocked" : "Pending",
        summary: auth
          ? `Authorised by ${st.submission_authorised_by || st.submitted?.by || "case owner"}`
          : ready
            ? "Ready for Case Owner authorisation"
            : blocked
              ? `${g?.gaps.length ?? 0} blocking item${g?.gaps.length === 1 ? "" : "s"} remaining`
              : "After readiness gate",
        detailLines: g?.gaps?.slice(0, 5).map((x) => x.reason) ?? [],
        tools: [],
        eventCount: auth ? 1 : 0,
      });
      continue;
    }

    if (node.id === "human_credit_decision") {
      const openQueries = (d.queries ?? []).filter((q) => q.status !== "resolved");
      const status: NodeStatus = declined
        ? "blocked"
        : approved
          ? "completed"
          : st.submitted
            ? "waiting"
            : "not_started";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: true,
        statusLabel: declined
          ? "Declined"
          : approved
            ? nice(st.credit_outcome)
            : st.submitted
              ? openQueries.length ? `${openQueries.length} query` : "Awaiting decision"
              : "Pending",
        summary: st.credit_outcome
          ? `Outcome: ${nice(st.credit_outcome)}`
          : st.submitted
            ? openQueries.length
              ? `Submitted · ${openQueries.length} open credit quer${openQueries.length === 1 ? "y" : "ies"}`
              : "Awaiting underwriter decision"
            : "After pack sent to Credit",
        detailLines: [
          st.credit_outcome ? `Decision: ${nice(st.credit_outcome)}` : "",
          ...openQueries.slice(0, 4).map((q) => `Open query #${q.id}: ${q.text}`),
        ].filter(Boolean),
        tools: [],
        eventCount: st.credit_outcome ? 1 : openQueries.length,
      });
      continue;
    }

    // --- Post-Approval Nodes ---
    if (node.id === "post_handoffs") {
      const visible = !declined;
      const agentEvs = eventsByActor.get("post_approval_agent") ?? [];
      const { chips } = deriveAgentTools(node, agentEvs, isRunning, openToolByActor);
      const [doneH, totalH] = countOf(handoffs, (h) => ["complete", "closed"].includes(h.status));
      const isAct = isRunning && activeAgentId === "post_approval_agent";
      const status: NodeStatus = !visible
        ? "not_started"
        : isAct
          ? "running"
          : totalH > 0 && doneH === totalH
            ? "completed"
            : approved
              ? "waiting"
              : "not_started";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: visible,
        statusLabel: status === "running" ? "Running" : status === "completed" ? "Complete" : status === "waiting" ? (totalH ? `${doneH}/${totalH} done` : "Ready") : "Pending",
        summary: totalH ? `${doneH} of ${totalH} handoffs complete` : approved ? "Ready to start handoffs" : "After credit approval",
        detailLines: handoffs.slice(0, 6).map((h) => `${nice(h.team || h.name || "Handoff")} — ${nice(h.status)}`),
        tools: chips,
        lastAt: agentEvs.at(-1)?.at,
        eventCount: agentEvs.length || doneH,
      });
      continue;
    }

    if (node.id === "post_conditions") {
      const visible = !declined && (st.credit_outcome === "approved with conditions" || conditions.length > 0);
      const [doneC, totalC] = countOf(conditions, (c) => c.status === "satisfied");
      const status: NodeStatus = !visible
        ? "not_started"
        : totalC > 0 && doneC === totalC
          ? "completed"
          : "waiting";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: visible,
        statusLabel: status === "completed" ? "Satisfied" : `${totalC - doneC} open`,
        summary: totalC ? `${doneC} of ${totalC} conditions satisfied` : "Conditions of approval",
        detailLines: conditions.slice(0, 6).map((c) => `${c.text || c.condition || "Condition"} — ${nice(c.status)}`),
        tools: [],
        eventCount: doneC,
      });
      continue;
    }

    if (node.id === "post_closure") {
      const visible = !declined;
      const agentEvs = eventsByActor.get("post_approval_agent") ?? [];
      const { chips } = deriveAgentTools(node, agentEvs, isRunning, openToolByActor);
      const allHandoffsDone = handoffs.length > 0 && handoffs.every((h) => ["complete", "closed"].includes(h.status));
      const allCondsDone = conditions.length === 0 || conditions.every((c) => c.status === "satisfied");
      const closed = Boolean(st.closed || (approved && allHandoffsDone && allCondsDone));
      const status: NodeStatus = !visible ? "not_started" : closed ? "completed" : approved ? "waiting" : "not_started";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: visible,
        statusLabel: closed ? "Closed" : approved ? "Pending" : "Pending",
        summary: closed
          ? (st.next_review_date ? `Closed · next review ${st.next_review_date}` : "Lifecycle complete")
          : approved
            ? "Awaiting handoffs & conditions"
            : "After post-approval",
        detailLines: [
          st.next_review_date ? `Next review date: ${st.next_review_date}` : "",
          closed ? "Case closed" : "",
        ].filter(Boolean),
        tools: chips,
        lastAt: agentEvs.at(-1)?.at,
        eventCount: chips.reduce((s, c) => s + c.count, 0),
      });
      continue;
    }

    // --- Orchestrator + Specialist Agent Nodes ---
    const agents = node.agents ?? [];
    const agentEvs = agents.flatMap((a) => eventsByActor.get(a) ?? []);
    const allNodeEvs = [...agentEvs, ...sysEvs];
    const { chips, hasIssue, activeTool } = deriveAgentTools(node, agentEvs, isRunning, openToolByActor);
    const isAct = isRunning && agents.some((a) => a === activeAgentId);
    const anyDone = agents.some((a) => completedActors.has(a));
    const allDone = agents.length > 0 && agents.every((a) => completedActors.has(a));
    const hasBlockedSys = sysEvs.some((e) => e.action === "submission_blocked");

    const caseClearedPrep = Boolean(st.submitted || g?.submission_may_be_authorised);
    const unresolvedDisc = discrepancies.some((x) => !(x.resolved_by || x.resolution));
    const openHitsCount = (st.hits_open ?? []).length;
    const allChecksDone = register.length > 0 && register.every((r) => r.status === "complete");
    const issueResolved = caseClearedPrep
      || (node.id === "entity_structure_agent" && !unresolvedDisc)
      || (node.id === "due_diligence_screening" && openHitsCount === 0 && allChecksDone);

    let status: NodeStatus = "not_started";
    if (isAct) {
      status = "running";
    } else if (node.id === "pack_transmit_agent") {
      status = st.submitted ? "completed" : hasBlockedSys ? "blocked" : "not_started";
    } else if (node.id === "pack_validation_agent" && g) {
      status = (st.submitted || g.submission_may_be_authorised) ? "completed" : g.result === "BLOCK" ? "blocked" : "waiting";
    } else if (allDone || (anyDone && !isRunning)) {
      status = hasIssue && !issueResolved ? "waiting" : "completed";
    } else if (allNodeEvs.length > 0) {
      status = hasIssue && !issueResolved ? "blocked" : isRunning ? "running" : "completed";
    }

    let statusLabel = "Pending";
    if (status === "running") statusLabel = activeTool ? toolName(activeTool) : "Running";
    else if (status === "completed") statusLabel = "Done";
    else if (status === "waiting") statusLabel = node.id === "pack_validation_agent" && g ? (GATE[g.result] ?? "Attention") : "Review";
    else if (status === "blocked") statusLabel = node.id === "pack_validation_agent" && g ? (GATE[g.result] ?? "Blocked") : "Blocked";

    const totalToolCalls = chips.reduce((acc, c) => acc + c.count, 0);
    let summary = node.subtitle;
    if (node.id === "pack_validation_agent" && g) {
      summary = `${g.completeness.display} complete · ${g.gaps.length} gap${g.gaps.length === 1 ? "" : "s"}`;
    } else if (node.id === "pack_transmit_agent" && st.submitted) {
      summary = `Pack v${st.submitted.pack_version} transmitted`;
    } else if (node.id === "entity_structure_agent" && st.registry_decision?.action === "REUSE") {
      summary = `Reused approved registry (${st.registry_decision.source})`;
    } else if (node.id === "entity_structure_agent" && st.registry_decision?.action === "TARGETED") {
      summary = `Targeted CH refresh (${(st.registry_decision.scopes ?? []).join(", ") || "officers"})`;
    } else if (node.id === "intake_classifier_agent" && st.case_id) {
      const relCount = Array.isArray(st.related_cases) ? st.related_cases.length : 0;
      summary = `${st.case_id} · ${relCount} related case${relCount === 1 ? "" : "s"}`;
    } else if (status === "running") {
      summary = activeTool ? `Running ${toolName(activeTool)}…` : "Executing now…";
    } else if (totalToolCalls > 0) {
      const activeGroups = chips.filter((c) => c.count > 0).length;
      summary = `${totalToolCalls} tool call${totalToolCalls === 1 ? "" : "s"} across ${activeGroups} step${activeGroups === 1 ? "" : "s"}`;
    } else if (sysEvs.length > 0) {
      summary = `Orchestrator coordinated (${sysEvs.length} event${sysEvs.length === 1 ? "" : "s"})`;
    }

    const detailLines = [
      ...sysEvs.map((e) => `Orchestrator: ${nice(e.action)}`),
      ...chips
        .filter((c) => c.count > 0 || c.status === "running")
        .map((c) => `${c.label}: ${c.count} call${c.count === 1 ? "" : "s"} (${nice(c.status)})`),
    ];

    nodesById.set(node.id, {
      node,
      status,
      visibleInLive: true,
      statusLabel,
      summary,
      detailLines,
      tools: chips,
      lastAt: allNodeEvs.at(-1)?.at,
      eventCount: allNodeEvs.length,
    });
  }

  let visibleCount = 0;
  let completedCount = 0;
  for (const s of nodesById.values()) {
    if (!s.visibleInLive) continue;
    visibleCount++;
    if (s.status === "completed") completedCount++;
  }

  let headline = `${completedCount} of ${visibleCount} steps completed`;
  if (isRunning && activeAgentId) {
    const activeNode = Array.from(nodesById.values()).find((x) => x.node.agents?.includes(activeAgentId!));
    headline = `Live: ${activeNode?.node.title ?? nice(activeAgentId)}${activeToolName ? ` · ${toolName(activeToolName)}` : ""}`;
  } else if (d.waiting?.length) {
    headline = `${d.waiting.length} human action${d.waiting.length === 1 ? "" : "s"} waiting · ${completedCount}/${visibleCount} done`;
  } else if (declined) {
    headline = `Credit declined · ${completedCount}/${visibleCount} steps`;
  } else if (completedCount === visibleCount && visibleCount > 0) {
    headline = `All ${visibleCount} steps complete`;
  }

  return {
    nodesById,
    activeAgentId,
    activeToolName,
    isRunning,
    completedCount,
    visibleCount,
    headline,
  };
}

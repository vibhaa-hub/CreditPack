import type { AuditEvent, CaseDetail, HumanTask, RegisterLine } from "../../api";
import { actionName, agentName, GATE, nice, toolName } from "../../words";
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
  tasks?: HumanTask[];
  responsible?: string;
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

export const personName = (name?: string | null) => name?.split("(")[0].trim() ?? "";

// A group can have several eligible roles. Only the inspector assigns roles to individual tasks.
function groupRoles(tasks: HumanTask[], owner: string | null) {
  const roles = new Set(tasks.flatMap(t => t.blocked_by?.length ? t.blocked_by : t.roles ?? []));
  if (roles.has("Account Manager") && roles.has("Wholesale Manager")) {
    roles.delete("Account Manager");
    roles.delete("Wholesale Manager");
    roles.add("Case Owner");
  }
  const people = new Set(tasks.map(t => personName(t.by)).filter(Boolean));
  if (tasks.length && tasks.every(t => t.status === "blocked" && t.blocked_by?.length)) {
    return `Waiting on ${[...roles].join(" / ")}`;
  }
  const actor = people.size === 1 ? [...people][0] : "";
  const name = actor || (roles.has("Case Owner") && tasks.some(t => t.status === "pending") ? personName(owner) : "");
  const label = [...roles].join(" / ");
  if (!label) return "No action required";
  return roles.size === 1 && name && name !== label ? `${label} - ${name}` : label;
}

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
    if (e.action === "run_started") {
      openToolByActor.clear();
      if (e.detail?.workflow === "preparation") {
        completedActors.clear();
        eventsByActor.clear();
        systemEventsByAction.clear();
      }
    }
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
      if (e.action === "screening_reused") completedActors.add(e.actor);
      const list = systemEventsByAction.get(e.action) ?? [];
      list.push(e);
      systemEventsByAction.set(e.action, list);
    }
  }

  for (const actor of doneAgents) completedActors.add(actor);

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
    if (node.stageId === "human_reviews") {
      const tasks = (d.human_tasks ?? []).filter(t => node.id === `human_${t.group}`);
      const order = { pending: 0, blocked: 1, complete: 2, reused: 3, excepted: 4 };
      tasks.sort((a, b) => order[a.status] - order[b.status] ||
        Number(b.action === "record_cra") - Number(a.action === "record_cra"));
      const open = tasks.filter(t => t.status === "pending" || t.status === "blocked");
      const blocked = open.some(t => t.status === "blocked");
      const status: NodeStatus = !tasks.length ? "not_started" : !open.length ? "completed"
        : blocked ? "blocked" : "waiting";
      const count = `${tasks.length - open.length} of ${tasks.length} complete`;
      const cra = open.some(t => t.action === "record_cra");
      const pricing = node.id === "human_pricing" ? tasks[0] : undefined;
      const pricingSummary = pricing?.status === "blocked" ? "Screening must finish before pricing review"
        : pricing?.action === "confirm_terms" ? (open.length ? "Confirm unchanged terms" : "Unchanged terms confirmed")
        : pricing?.action === "authorise_pricing" ? (open.length ? "Pricing approval required" : "Pricing authorised")
        : pricing ? "Lending request needed first" : "";
      nodesById.set(node.id, {
        node, tasks, status, visibleInLive: tasks.length > 0,
        responsible: groupRoles(open.length ? open : tasks, d.owner),
        statusLabel: !tasks.length ? "Not applicable" : !open.length ? (tasks.every(t => t.status === "reused") ? "Reused" : "Complete")
          : blocked ? "Blocked" : `${open.length} pending`,
        summary: pricingSummary || (cra ? `CRA pending - ${count}` : blocked ? `Waiting on other steps - ${count}` : count),
        detailLines: [], tools: [], eventCount: 0,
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
        responsible: openQueries.length && !st.credit_outcome
          ? `Case Owner - ${personName(openQueries[0].owner || d.owner) || "Query response"}`
          : personName(st.outcome_recorded_by) ? `Credit Underwriter - ${personName(st.outcome_recorded_by)}` : "Credit Underwriter",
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
          ...(d.queries ?? []).map(q => `Query #${q.id} (${nice(q.status)}): ${q.text}`),
        ].filter(Boolean),
        tools: [],
        eventCount: (st.credit_outcome ? 1 : 0) + (d.queries?.length ?? 0),
      });
      continue;
    }

    // --- Post-Approval Nodes ---
    if (node.id === "post_handoffs") {
      const agentEvs = (eventsByActor.get("post_approval_agent") ?? []).filter(e => e.tool === "initiate_handoffs");
      const { chips } = deriveAgentTools(node, agentEvs, isRunning, openToolByActor);
      const [doneH, totalH] = countOf(handoffs, h => h.status === "complete" || (h.status === "closed" && !!h.reason?.trim()));
      const isAct = isRunning && activeAgentId === "post_approval_agent" && (!activeToolName || activeToolName === "initiate_handoffs");
      const status: NodeStatus = !approved
        ? "not_started"
        : isAct
          ? "running"
          : totalH > 0 && doneH === totalH
            ? "completed"
            : "waiting";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: true,
        responsible: totalH ? "Operations" : "Case Owner / Operations",
        statusLabel: status === "running" ? "Running" : status === "completed" ? "Complete" : status === "waiting" ? (totalH ? `${doneH}/${totalH} done` : "Ready") : "Not started",
        summary: totalH ? `${doneH} of ${totalH} handoffs complete` : approved ? "Ready to start handoffs" : "After credit approval",
        detailLines: handoffs.map((h) => `${nice(h.task || h.team || h.name || "Handoff")} (${personName(h.owner) || "Operations"}) — ${nice(h.status)}`),
        tools: chips,
        lastAt: agentEvs.at(-1)?.at,
        eventCount: agentEvs.length || doneH,
      });
      continue;
    }

    if (node.id === "post_conditions") {
      const visible = !approved || st.credit_outcome === "approved with conditions" || conditions.length > 0;
      const conditionRows = (st.conditions ?? conditions.map(c => c.condition)).map((name: string, i: number) =>
        conditions[i]?.condition === name ? conditions[i] : { condition: name, status: "open" });
      const [doneC, totalC] = countOf<Rec>(conditionRows, c => c.status === "satisfied" && !!c.evidence?.trim());
      const status: NodeStatus = !approved
        ? "not_started"
        : totalC > 0 && doneC === totalC
          ? "completed"
          : "waiting";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: visible,
        statusLabel: status === "not_started" ? "Not started" : status === "completed" ? "Satisfied" : totalC ? `${totalC - doneC} open` : "Review conditions",
        summary: status === "not_started" ? "If approved with conditions" : totalC ? `${doneC} of ${totalC} conditions satisfied` : "Conditions of approval",
        detailLines: conditionRows.map((c: Rec) => `${c.text || c.condition || "Condition"} — ${c.status === "satisfied" && !c.evidence?.trim() ? "Evidence missing" : nice(c.status)}`),
        tools: [],
        eventCount: doneC,
      });
      continue;
    }

    if (node.id === "post_closure") {
      const agentEvs = (eventsByActor.get("post_approval_agent") ?? []).filter(e => e.tool && e.tool !== "initiate_handoffs");
      const { chips } = deriveAgentTools(node, agentEvs, isRunning, openToolByActor);
      const closed = d.lifecycle === "completed";
      const nextReview = st.next_review?.due ?? st.next_review_date;
      const checking = isRunning && activeAgentId === "post_approval_agent" && ["check_case_closure", "next_review_date"].includes(activeToolName ?? "");
      const status: NodeStatus = !approved ? "not_started" : checking ? "running" : closed ? "completed" : "waiting";
      nodesById.set(node.id, {
        node,
        status,
        visibleInLive: true,
        statusLabel: status === "not_started" ? "Not started" : closed ? "Closed" : "Pending",
        summary: closed
          ? (nextReview ? `Closed · next review ${nextReview}` : "Lifecycle complete")
          : approved
            ? d.lifecycle === "terms mismatch" ? "Approved terms do not match" : "Awaiting handoffs & conditions"
            : "After post-approval",
        detailLines: [
          nextReview ? `Next review date: ${nextReview}` : "",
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
    const allNodeEvs = [...agentEvs, ...sysEvs].sort((a, b) => a.seq - b.seq);
    const { chips, hasIssue, activeTool } = deriveAgentTools(node, agentEvs, isRunning, openToolByActor);
    const isAct = isRunning && agents.some(a => a === activeAgentId || openToolByActor.has(a));
    const failed = ["failed", "interrupted"].includes(d.status.state) && agents.includes(d.status.failed_step ?? "");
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
    if (failed) {
      status = "blocked";
    } else if (isAct) {
      status = "running";
    } else if (node.id === "pack_transmit_agent") {
      status = st.submitted ? "completed" : st.submission_authorised_by && g?.submission_may_be_authorised
        ? "waiting" : hasBlockedSys ? "blocked" : "not_started";
    } else if (node.id === "pack_validation_agent" && g) {
      status = (st.submitted || g.submission_may_be_authorised) ? "completed" : g.result === "BLOCK" ? "blocked" : "waiting";
    } else if (allDone) {
      status = hasIssue && !issueResolved ? "waiting" : "completed";
    } else if (anyDone || allNodeEvs.length > 0) {
      status = hasIssue && !issueResolved ? "blocked" : isRunning ? "running" : "waiting";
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

    const waitingToSend = node.id === "pack_transmit_agent" && status === "waiting";
    if (waitingToSend) summary = "Authorised and ready to send";
    if (failed) summary = "Run stopped at this step";
    const detailLines = [
      ...sysEvs.map(e => e.action === "screening_reused" ? `${agentName(e.actor)}: screening reused` : actionName(e.action)),
      ...agents.filter(a => completedActors.has(a)).map(a => `${agentName(a)} complete`),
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
      responsible: waitingToSend ? "Case Owner" : undefined,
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

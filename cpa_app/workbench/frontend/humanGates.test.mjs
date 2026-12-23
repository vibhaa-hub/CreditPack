import { test } from "node:test";
import assert from "node:assert/strict";
import { build } from "esbuild";

const bundle = await build({ entryPoints: ["src/components/workflow/workflowState.ts"], bundle: true,
  format: "esm", write: false, platform: "node" });
const { deriveWorkflowState } = await import("data:text/javascript;base64," + Buffer.from(bundle.outputFiles[0].contents).toString("base64"));
const workflow = tasks => deriveWorkflowState({ state: {}, status: {state: "finished"}, human_tasks: tasks, waiting: [] }, []);
const cra = {group: "risk", action: "record_cra", status: "pending"};
test("six groups on baseline and only applicable groups in live mode", () => {
  const groups = [...workflow([cra]).nodesById.values()].filter(x => x.node.stageId === "human_reviews");
  assert.equal(groups.length, 6);
  assert.deepEqual(groups.filter(x => x.visibleInLive).map(x => x.node.id), ["human_risk"]);
});
test("CRA refresh changes the live group without a new agent event", () => {
  const risk = status => workflow([{...cra, status}, {group: "risk", status: "reused"}]).nodesById.get("human_risk");
  assert.match(risk("pending").summary, /CRA pending.*1 of 2/);
  assert.equal(risk("complete").status, "completed");
  assert.equal(risk("excepted").status, "completed");
  assert.equal(risk("blocked").status, "blocked");
  assert.equal(risk("pending").status, "waiting");
});

import { readFileSync } from "node:fs";
test("all deployed agents and major workflow events are represented", () => {
  const manifest = readFileSync("../../cpa_agents/ldu/manifest.yaml", "utf8");
  const agents = [...manifest.matchAll(/^ +agents: \[([^\]]+)\]/gm)].flatMap(m => m[1].split(",").map(n => n.trim()));
  assert.ok(agents.length > 0);
  const nodes = [...workflow([]).nodesById.values()].map(s => s.node);
  assert.deepEqual(new Set(nodes.flatMap(n => n.agents ?? [])), new Set(agents));
  const events = nodes.flatMap(n => n.systemActions ?? []);
  for (const action of ["registry_finalized", "screening_reused", "dt1_decisions", "awaiting_humans", "submission_gate", "submission_blocked"]) {
    assert.ok(events.includes(action), action);
  }
});

test("live roles follow current work without borrowing a role from a completed action", () => {
  const role = task => workflow([{group:"pricing", status:"pending", ...task}]).nodesById.get("human_pricing").responsible;
  assert.equal(role({action:"authorise_pricing", roles:["Pricing Authority"]}), "Pricing Authority");
  assert.equal(role({action:"confirm_terms", roles:["Case Owner"]}), "Case Owner");
  assert.equal(role({status:"blocked", blocked_by:["Financial Crime Analyst"]}), "Waiting on Financial Crime Analyst");
  assert.equal(role({action:"authorise_pricing", status:"complete", roles:["Pricing Authority"], by:"Mary (pc2, pricing_authority)"}), "Pricing Authority - Mary");
  const risk = workflow([{...cra, roles:["Onboarding Analyst","Financial Crime Analyst"], status:"complete"},
    {...cra, action:"disposition_hit", roles:["Financial Crime Analyst"]}]).nodesById.get("human_risk");
  assert.equal(risk.responsible, "Financial Crime Analyst");
});

test("post approval requires condition evidence and actual closure eligibility", () => {
  const d = {state:{credit_outcome:"approved with conditions", conditions:["Insurance"],
    conditions_status:[{condition:"Insurance",status:"satisfied"}],handoffs:[{status:"complete"}]},
    status:{state:"finished"},lifecycle:"conditions outstanding"};
  const node = id => deriveWorkflowState(d,[]).nodesById.get(id);
  assert.equal(node("post_closure").status,"waiting");
  assert.equal(node("post_conditions").status,"waiting");
  d.state.conditions_status[0].evidence="Policy";
  d.lifecycle="completed";
  assert.equal(node("post_closure").status,"completed");
  assert.equal(node("post_conditions").status,"completed");
});

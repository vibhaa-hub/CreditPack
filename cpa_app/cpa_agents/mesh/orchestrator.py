"""Credit Pack Orchestrator (Arch 3.2, L5): a deterministic ADK Workflow per run. Sequencing,
parallel evidence assembly, merges and gate routing are graph edges, not model choices. A human
gate is the end of a run; the next run starts from persisted session state.

preparation:
  START -> capture_request -> intake_classifier_agent
        -> [ entity_structure_agent -> due_diligence(sanctions || identity || adverse_media -> merge -> dd_summary_agent) ]
        || [ document_ingestion_agent ]
        -> evidence_join -> bureau_external_agent -> merge_evidence -> gap_consolidator_agent -> pack_request_agent -> financial_analysis_agent
        -> narrative_drafting(background || management || conduct || security_esg -> merge -> critic)
        -> pack_validation_agent -> await_humans
submission:     START -> submission_gate --pass--> pack_transmit_agent ; --blocked--> report_blocked
post_approval:  START -> post_approval_agent
"""
from datetime import date

from google.adk.agents import Context
from google.adk.workflow import START, JoinNode, Workflow

from ..ldu.limits import check_overrides
from ..ldu.manifest import check_agents, get_manifest
from ..rules.gate import evaluate
from ..rules.policy import load_policy
from ..tools._common import merge_partitions, merged_view
from .agents import build
from .callbacks import audit_system


# ---------- deterministic steps (function nodes) ----------
def capture_request(ctx: Context):
    """Keep the incoming request text in state so specialists can read it as data."""
    parts = getattr(getattr(ctx, "user_content", None), "parts", None) or []
    text = "".join(getattr(p, "text", "") or "" for p in parts).strip()
    if text and not ctx.state.get("request_text"):
        ctx.state["request_text"] = text
    audit_system(ctx, "request_captured", {"chars": len(text)})


def _merge(ctx: Context, label: str):
    delta = merge_partitions(ctx.state)
    for k, v in delta.items():
        ctx.state[k] = v
    audit_system(ctx, label, {"merged_keys": sorted(k for k in delta if "@" not in k)})


def merge_due_diligence(ctx: Context):
    _merge(ctx, "merge_due_diligence")


def merge_drafts(ctx: Context):
    _merge(ctx, "merge_drafts")


def merge_evidence(ctx: Context):
    _merge(ctx, "merge_evidence")
    from ..rules.applicability import resolve
    st = merged_view(ctx.state)
    if st.get("dt1_version"):
        assessment = resolve(st, load_policy(), date.today().isoformat())
        ctx.state["applicability"] = assessment
        ctx.state["activity_decisions"] = assessment["activities"]
        audit_system(ctx, "dt1_decisions", assessment)


def await_humans(ctx: Context):
    """End of the preparation run: humans act next (hit disposition, CRA, review, pricing, submission)."""
    st = merged_view(ctx.state)
    audit_system(ctx, "awaiting_humans", {"gate_status": st.get("gate_status"),
                                          "pending_human": st.get("pending_human") or []})


def submission_gate(ctx: Context):
    """Deterministic gate before transmission: DT-2 must allow submission and the accountable owner
    must have authorised. Routes 'pass' or 'blocked'."""
    st = merged_view(ctx.state)
    res = evaluate(st, load_policy(), date.today().isoformat())
    ok = res["submission_may_be_authorised"] and bool(st.get("submission_authorised_by"))
    from ..rules.applicability import fingerprint
    if st.get("submission_authorised_by") and st.get("dt1_version") and st.get("authorised_decisions") != fingerprint(res["applicability"]):
        ok = False
        ctx.state["submission_authorised_by"] = None
    if st.get("applicability") != res["applicability"]:
        ctx.state["applicability"] = res["applicability"]
        audit_system(ctx, "dt1_decisions", res["applicability"])
    ctx.state["gate_status"] = "PASS" if res["submission_may_be_authorised"] else "BLOCKED"
    ctx.state["gate_result"] = {k: res[k] for k in ("result", "deciding_rule", "gaps", "advisories", "completeness",
                                                    "mandatory_items", "policy_version", "as_at")}
    audit_system(ctx, "submission_gate", {"result": res["result"], "authorised": bool(st.get("submission_authorised_by")),
                                          "route": "pass" if ok else "blocked"})
    ctx.route = "pass" if ok else "blocked"


def report_blocked(ctx: Context):
    st = merged_view(ctx.state)
    audit_system(ctx, "submission_blocked", {"gaps": [g["reason"] for g in (st.get("gate_result") or {}).get("gaps", [])],
                                             "authorised": bool(st.get("submission_authorised_by"))})


# ---------- workflows ----------
def build_workflows(llm=None, dispatch=None) -> dict:
    """The three run workflows. `dispatch` (an ldu.dispatch.Dispatcher) runs agent steps on their
    LDUs; omit it to run every agent in-process (tests, `adk web`)."""
    agents = build(llm)
    check_agents(agents)                # every built agent is in exactly one LDU (deployable-units spec)
    check_overrides(get_manifest())     # every CPA_LDU_<NAME>_* override names a manifest LDU
    # With a dispatcher, each agent node becomes a remote step on the agent's LDU (same name, same
    # place in the graph); without one, the agents run in this process as before.
    a = {n: dispatch.node(n) for n in agents} if dispatch else agents
    due_diligence = Workflow(name="due_diligence", edges=[
        (START, (a["dd_sanctions_agent"], a["dd_identity_agent"], a["dd_adverse_media_agent"]), JoinNode(name="dd_join"),
         merge_due_diligence, a["dd_summary_agent"]),
    ])
    narrative_drafting = Workflow(name="narrative_drafting", edges=[
        (START, (a["nd_business_background_agent"], a["nd_management_assessment_agent"], a["nd_conduct_performance_agent"],
                 a["nd_security_esg_agent"]), JoinNode(name="drafts_join"), merge_drafts, a["nd_critic_agent"]),
    ])
    evidence_join = JoinNode(name="evidence_join")
    preparation = Workflow(name="cpa_preparation", edges=[
        (START, capture_request, a["intake_classifier_agent"], (a["entity_structure_agent"], a["document_ingestion_agent"])),
        (a["entity_structure_agent"], due_diligence, evidence_join),
        (a["document_ingestion_agent"], evidence_join),
        (evidence_join, a["bureau_external_agent"], merge_evidence, a["gap_consolidator_agent"], a["pack_request_agent"], a["financial_analysis_agent"],
         narrative_drafting, a["pack_validation_agent"], await_humans),
    ])
    submission = Workflow(name="cpa_submission", edges=[
        (START, submission_gate),
        (submission_gate, {"pass": a["pack_transmit_agent"], "blocked": report_blocked}),
    ])
    post_approval = Workflow(name="cpa_post_approval", edges=[(START, a["post_approval_agent"])])
    return {"preparation": preparation, "submission": submission, "post_approval": post_approval,
            "agents": agents, "due_diligence": due_diligence, "narrative_drafting": narrative_drafting}

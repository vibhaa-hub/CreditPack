"""P-12 as callbacks on every agent: append-only, hash-chained audit trail in the case store."""
from ..store import get_store


def state_dict(ctx) -> dict:
    """Plain copy of session state without ADK-internal or temporary keys."""
    raw = ctx.state.to_dict() if hasattr(ctx.state, "to_dict") else dict(ctx.state)
    return {k: v for k, v in raw.items() if not k.startswith(("_", "temp:"))}


SCREENING = {
    "dd_identity_agent": ("kyc", "aml", "idv"),
    "dd_sanctions_agent": ("sanctions",),
    "dd_adverse_media_agent": ("adverse_media",),
}


def plan_screening(callback_context):
    """Skip a model turn only for a completely covered worker. Gates always recompute."""
    from google.genai import types
    from ..rules import applicability as dt
    from ..tools._common import merged_view, policy, today

    ctx = callback_context
    kinds = SCREENING[ctx.agent_name]
    st = ctx.state
    marker = (st.get("checklist") or {}).get("media" if "adverse_media" in kinds else "checks")
    if not st.get("dt1_version") or (marker != "C" and set(st.get("case_types") or []) != {dt.DIRECTOR}):
        return None
    assessment = dt.resolve(merged_view(st), policy(), today())
    assigned = [k for k in assessment["items"] if k.split("/")[-1] in kinds]
    pending = [k for k in assigned if assessment["items"][k]["decision"] != "REUSE"]
    if not assigned or len(pending) == len(assigned):
        return None
    if pending:
        st["temp:pending_" + ctx.agent_name] = pending
        return None
    source = assessment["source"]
    summary = f"Reused {len(assigned)} approved checks from {source['case_id']} version {source['version']}."
    st[ctx.agent_name + "_summary"] = summary
    get_store().append_event(ctx.session.id, "system", ctx.agent_name, "screening_reused",
                             detail={"items": assigned, "source": source["case_id"], "digest": source["sha256"]})
    return types.Content(role="model", parts=[types.Part(text=summary)])


def audit_before_tool(tool, args, tool_context):
    get_store().append_event(tool_context.session.id, "agent", tool_context.agent_name, "tool_called",
                             tool=tool.name, args=args)
    return None  # None = allow the call


def audit_after_tool(tool, args, tool_context, tool_response):
    status = tool_response.get("status") if isinstance(tool_response, dict) else None
    get_store().append_event(tool_context.session.id, "agent", tool_context.agent_name, "tool_result",
                             tool=tool.name, result_status=status, detail=tool_response)
    return None  # None = keep the tool's own response


def audit_after_agent(callback_context):
    store = get_store()
    sid = callback_context.session.id
    if callback_context.agent_name == "entity_structure_agent":
        from ..tools.entity import conditional_registry, finalize_registry
        st = callback_context.state
        if conditional_registry(st):
            result = finalize_registry(st)
            decision = st.get("registry_decision") or {}
            detail = {"status": result["status"], "action": decision.get("action"),
                      "source": decision.get("source"), "reason": decision.get("reason"),
                      "scopes": decision.get("scopes"), "discrepancies": len(st.get("registry_discrepancies") or [])}
            store.append_event(sid, "system", callback_context.agent_name, "registry_finalized", detail=detail)
    snap = store.save_snapshot(sid, callback_context.agent_name, state_dict(callback_context))
    store.append_event(sid, "agent", callback_context.agent_name, "agent_complete",
                       detail={"snapshot_id": snap})
    return None


def audit_system(ctx, action: str, detail: dict | None = None):
    """Audit event for a deterministic workflow step (function node)."""
    get_store().append_event(ctx.session.id, "system", "orchestrator", action, detail=detail)

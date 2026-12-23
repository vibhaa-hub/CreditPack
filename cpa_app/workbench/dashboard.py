"""Read-only dashboard status derived from current case evidence and work."""
from cpa_agents.rules.applicability import lifecycle
from .permissions import ACTIONS, CASE_OWNERS, ROLES


def display_name(value):
    # Owners and handoffs may include an audit suffix such as "(jsmith, account_manager)".
    return " ".join((value or "").split("(")[0].split())


def dashboard(st, run, gate, tasks, queries=()):
    names, roles = {}, {}
    owner = display_name(st.get("owner") or st.get("wb_owner"))
    state = run["state"]
    active = state in ("running", "queued", "waiting")
    error = {"failed": "Run failed", "interrupted": "Run interrupted"}.get(state)
    running = {"running": "Running", "queued": "Queued", "waiting": "Waiting for worker"}.get(state)
    submitted = bool(st.get("submitted") or st.get("credit_outcome"))
    outcome = st.get("credit_outcome")

    def person(name):
        name = display_name(name)
        if name:
            names.setdefault(name.casefold(), name)
        return bool(name)

    def role(key):
        label = ROLES[key]
        roles[label.casefold()] = label

    def assign(action):
        allowed = ACTIONS[action]
        if set(CASE_OWNERS).issubset(allowed) and person(owner):
            allowed = [key for key in allowed if key not in CASE_OWNERS]
        for key in allowed:
            role(key)

    def result(stage, progress, readiness="Submitted"):
        return {"stage": stage, "progress": progress, "readiness": readiness,
                "waiting_on": [*names.values(), *(roles[k] for k in sorted(roles) if k not in names)]}

    if outcome == "declined":
        return result("Declined", "Stopped")
    if outcome == "referred":
        role("credit_underwriter")
        return result("Referred", "Awaiting credit review")
    if outcome in ("approved", "approved with conditions"):
        phase = lifecycle(st)
        if phase == "completed":
            return result("Completed", "Completed")
        if active:
            return result("Post-approval", running)
        if phase == "awaiting handoffs":
            assign("run_post_approval")
            return result("Post-approval", error or "Pending post-approval")
        for handoff in st.get("handoffs") or []:
            if handoff.get("status") == "complete" or (
                handoff.get("status") == "closed" and str(handoff.get("reason") or "").strip()
            ):
                continue
            if not person(handoff.get("owner")):
                role("operations")
        if phase in ("conditions outstanding", "handoff review", "terms mismatch"):
            role("operations")
        progress = {"conditions outstanding": "Awaiting condition evidence",
                    "handoff review": "Handoff needs review",
                    "terms mismatch": "Terms need review"}.get(phase, "Awaiting handoffs")
        return result("Post-approval", error or progress)
    if submitted:
        pending = [q for q in queries if q.get("status") != "resolved"]
        if pending:
            for query in pending:
                if not person(query.get("owner")):
                    assign("resolve_query")
            return result("Credit review", "Awaiting query response")
        role("credit_underwriter")
        return result("Credit review", "Awaiting credit decision")

    sending = run.get("workflow") == "submission"
    current = (gate or {}).get("result") or st.get("gate_status")
    blocked = current in ("BLOCK", "BLOCKED") or bool((gate or {}).get("gaps"))
    if active:
        return result("Submission" if sending else "Preparation", running,
                      "Sending" if sending else "Under review")
    if error:
        assign("run_submission" if sending else "run_preparation")
        return result("Submission" if sending else "Preparation", error,
                      "Blocked" if blocked else "Under review")

    for task in tasks:
        if task["status"] == "pending":
            assign(task["action"])
    if blocked or any(t["status"] in ("pending", "blocked") and t["group"] != "submission" for t in tasks):
        return result("Human review", "Awaiting human action" if names or roles else "Needs review", "Blocked")
    if current in ("PASS", "ADVISORY"):
        authorised = bool(st.get("submission_authorised_by"))
        assign("run_submission" if authorised else "authorise_submission")
        return result("Submission", "Awaiting submission" if authorised else "Awaiting authorisation",
                      "Ready with notes" if current == "ADVISORY" else "Ready")
    if state == "finished":
        assign("run_preparation")
        return result("Preparation", "Needs review", "Under review")
    return result("New", "Not started", "Not checked")

"""Read-only pre-submission work, shared by the workflow, case summary and queues."""
from cpa_agents.rules.gate import REGISTRY_MANUAL_ITEM, SECURITY_SECTION
from .permissions import ACTIONS, ROLES, can


def human_tasks(st, gate, recon):
    gate = gate or {}
    tasks = []
    submitted = bool(st.get("submitted"))
    gaps = [] if submitted else gate.get("gaps", [])
    activities = gate.get("applicability", st.get("applicability") or {}).get("activities", {})
    exceptions = {(a["exception"]["rule"], a["exception"]["item"])
                  for a in gate.get("advisories", []) if a.get("exception")}

    def add(group, action, tab, title, status="pending", *, alternative=False, blocker=None, by=None):
        if submitted and status in ("pending", "blocked"):
            return
        owner_only = action in ("confirm_terms", "authorise_submission")
        # Approved exceptions are history. There is no pending exception approver to assign.
        roles = [] if status in ("excepted", "reused") or not action else [ROLES[r] for r in ACTIONS[action]]
        if owner_only:
            roles = ["Case Owner"]
        tasks.append(dict(group=group, action=action, tab=tab, item=title, status=status,
                          roles=roles, alternative=alternative, by=by if status == "complete" else None,
                          blocked_by=[ROLES[r] for r in ACTIONS[blocker]] if blocker else []))

    for key, action, title in (
        ("possible_duplicates", "resolve_duplicate_party", "Review possible duplicate"),
        ("registry_discrepancies", "resolve_discrepancy", "Resolve registry discrepancy"),
    ):
        for row in st.get(key) or []:
            subject = row.get("name") or row.get("field") or "party"
            add("documents", action, "evidence", f"{title}: {subject}",
                "complete" if row.get("resolved_by") else "pending", by=row.get("resolved_by"))

    for item in recon:
        if item["severity"] == "BLOCK":
            add("financial", "explain_difference", "analysis", item["review"]["title"],
                "complete" if item.get("explained") else "pending", by=(item.get("explained") or {}).get("by"))

    hits = st.get("hits_open") or []
    resolved = st.get("hit_dispositions") or []
    hit_keys = {(h.get("party_id"), h.get("check")) for h in hits}
    for rows, status in ((hits, "pending"), (resolved, "complete")):
        for h in rows:
            who = h.get("party_name") or h.get("party") or h.get("party_id")
            check = str(h.get("check") or "screening").replace("_", " ")
            add("risk", "disposition_hit", "checks", f"Review {check} match for {who}", status, by=h.get("by"))
    if st.get("case_halted") and not submitted:
        add("risk", "disposition_hit", "checks", "Case halted after a confirmed match", "blocked")

    for row in gate.get("check_register", []):
        kind = row["check"]
        cra = kind == "cra"
        if (row.get("party_id"), kind) in hit_keys or row.get("dispositioned"):
            continue
        if row["status"] == "complete" and not (cra or row.get("manual") or row.get("reused")):
            continue
        decision = (gate.get("applicability") or {}).get("items", {}).get(row["item"], {})
        paused = bool(hits) and str(decision.get("reason", "")).startswith("paused:")
        if ("R2", row["item"]) in exceptions:
            status = "excepted"
        elif row["status"] == "complete":
            status = "reused" if row.get("reused") else "complete"
        elif paused or (row.get("name_resolved") is False and kind == "sanctions"):
            status = "blocked"
        else:
            status = "pending"
        if cra:
            title = "Renew the CRA outcome" if row["status"] == "reperform" else "Record the CRA outcome"
        else:
            name = {"adverse_media": "adverse media", "sanctions": "sanctions"}.get(kind, kind.upper())
            title = f"Check {name} for {row['party']}"
        if status == "blocked":
            title += " after screening review" if paused else " after name verification"
        blocker = None
        if status == "blocked":
            blocker = "disposition_hit" if paused else "resolve_discrepancy"
        add("risk", "record_cra" if cra else "record_manual_check", "evidence" if blocker == "resolve_discrepancy" else "checks", title, status,
            blocker=blocker, by=st.get("cra_recorded_by") if cra else row.get("performed_by"),
            alternative=status == "pending" and row["status"] in ("outstanding", "open", "reperform"))

    sections = st.get("sections") or {}
    flagged = {gap["section"] for gap in gaps if gap.get("section")}
    for name in sorted(set(sections) | flagged):
        if name == SECURITY_SECTION and (st.get("checklist") or {}).get("security") == "N/A":
            continue
        section = sections.get(name) or {}
        if section.get("reviewed") and name in flagged:
            add("pack", "run_preparation", "narrative", f"Correct and prepare section {name.replace('_', ' ')}")
        elif not (section.get("text") or "").strip():
            add("pack", "run_preparation", "narrative", f"Prepare section {name.replace('_', ' ')}")
        else:
            add("pack", "review_section", "narrative", f"Review section {name.replace('_', ' ')}",
                "complete" if section.get("reviewed") and name not in flagged else "pending", by=section.get("reviewed_by"))

    requirements = {gap.get("requirement") for gap in gaps}
    for gap in gaps:
        req, info = gap.get("requirement"), gap.get("info_class")
        if info or req == "registration":
            add("documents", "record_consent" if info == "consent" else "upload_document",
                "documents", gap["reason"])
        elif req == "credit_reference":
            add("documents", "record_credit_report", "evidence", "Provide a current credit report",
                alternative=gap["rule"] == "R6")
        elif gap.get("item") == REGISTRY_MANUAL_ITEM:
            add("documents", "record_registry_verification", "evidence", "Verify the company registry details",
                alternative=True)
        elif gap["rule"] == "R6":
            if gap.get("item"):
                add("documents", "upload_document", "documents", gap["reason"], alternative=True)
            else:
                add("documents", "run_preparation", "evidence", "Refresh the company registry record")
        elif gap["rule"] == "R1" and not req and not gap.get("section") and not gap.get("item"):
            add("documents", "run_preparation", "documents", gap["reason"])
    if any(i.get("info_class") == "consent" for i in st.get("info_items") or []):
        add("documents", "record_consent", "documents", "Consent to searches", "complete")
    if st.get("credit_reference") and "credit_reference" not in requirements:
        add("documents", "record_credit_report", "evidence", "Credit report", "complete")
    if st.get("registry_verification") and not any(g.get("item") == REGISTRY_MANUAL_ITEM for g in gaps):
        add("documents", "record_registry_verification", "evidence", "Registry verification", "complete")
    for rule, item in sorted(exceptions):
        if rule != "R2":
            add("submission", "authorise_exception", "gate", f"Exception approved for {item}", "excepted")

    request = activities.get("request", {})
    decision = request.get("decision")
    # A proposal always needs independent pricing approval. A no-change review
    # is only available when DT-1 explicitly permits it and no proposal exists.
    if st.get("lending_request"):
        approver = st.get("pricing_authorised_by")
        approved = approver and "pricing_authorised_by" not in requirements
        add("pricing", "authorise_pricing", "request", "Authorise pricing and terms",
            "complete" if approved else "pending", by=approver)
    elif decision in ("CONFIRM", "CONFIRMED") or (submitted and st.get("terms_confirmation")):
        add("pricing", "confirm_terms", "request", "Confirm unchanged approved terms",
            "complete" if submitted or decision == "CONFIRMED" else "pending",
            by=(st.get("terms_confirmation") or {}).get("by"))
    elif "lending_request" in requirements and decision != "NOT_APPLICABLE":
        if hits and str(request.get("reason", "")).startswith("paused:"):
            add("pricing", None, "checks", "Pricing is on hold until the screening match is reviewed",
                "blocked", blocker="disposition_hit")
        else:
            add("pricing", "run_preparation", "request", "Provide the lending request before pricing approval")

    if submitted:
        add("submission", "authorise_submission", "submission", "Authorise submission to Credit", "complete", by=st.get("submission_authorised_by"))
    elif gate:
        ready = gate["submission_may_be_authorised"] and not gaps and not any(
            t["status"] in ("pending", "blocked") for t in tasks)
        authorised = ready and st.get("submission_authorised_by")
        add("submission", "authorise_submission", "submission", "Authorise submission to Credit",
            "complete" if authorised else "pending" if ready else "blocked", by=st.get("submission_authorised_by"))
    return tasks


def queue_tasks(st, tasks, user=None):
    rows = []

    def enqueue(action, title, tab, roles=None):
        decision = can(user, action, st) if user else None
        if user and not decision:
            return
        role = decision.role if decision else ACTIONS[action][0]
        row = dict(role=role, item=title, tab=tab)
        if roles and not user:
            row["roles"] = roles
        rows.append(row)

    for task in tasks:
        if task["status"] == "pending":
            enqueue(task["action"], task["item"], task["tab"], task["roles"])
    if st.get("submitted"):
        if not st.get("credit_outcome"):
            enqueue("record_outcome", "Assess the pack and record the outcome", "credit")
        for h in st.get("handoffs") or []:
            if h["status"] not in ("complete", "closed"):
                enqueue("update_handoff", f"Handoff: {h['task']}", "handoffs")
    elif any(t["action"] == "authorise_submission" and t["status"] == "complete" for t in tasks):
        enqueue("run_submission", "Run the submission step", "submission")
    return rows

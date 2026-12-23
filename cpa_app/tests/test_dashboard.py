"""Case list labels must describe current work, including after an agent has finished."""
import pytest

from workbench.dashboard import dashboard
from test_workbench_app import app, login, open_case, wait_run  # noqa: F401

FINISHED = dict(state="finished", workflow="preparation")
OWNER = "Jane Smith (Account Manager)"
APPROVED = dict(submitted={"pack_version": 1}, owner=OWNER, credit_outcome="approved")


def task(action, group="documents", status="pending"):
    return dict(action=action, group=group, status=status)


def test_dashboard_rechecks_gate_and_shows_unique_names_or_roles():
    tasks = [task("record_consent"), task("review_section", "pack"), task("record_cra", "risk"),
             task("disposition_hit", "risk"), task("authorise_pricing", "pricing"),
             task("confirm_terms", "pricing", "blocked")]
    current = dashboard(dict(gate_status="PASS", owner=OWNER), FINISHED, {"result": "BLOCK"}, tasks)
    assert current == dict(stage="Human review", progress="Awaiting human action", readiness="Blocked",
                           waiting_on=["Jane Smith", "Financial Crime Analyst", "Onboarding Analyst", "Pricing Authority"])


@pytest.mark.parametrize("state,progress", [
    ("running", "Running"), ("waiting", "Waiting for worker"), ("queued", "Queued"),
    ("failed", "Run failed"), ("interrupted", "Run interrupted")])
def test_live_run_overrides_previous_results(state, progress):
    row = dashboard({"gate_status": "PASS"}, {"state": state}, None, [])
    assert row["stage"] == "Preparation" and row["progress"] == progress
    assert row["readiness"] == "Under review"


def test_submission_and_credit_queries():
    st = dict(owner=OWNER, gate_status="BLOCKED")
    gate = {"result": "PASS"}
    row = dashboard(st, FINISHED, gate, [task("authorise_submission", "submission")])
    assert row["readiness"] == "Ready" and row["progress"] == "Awaiting authorisation"
    assert row["waiting_on"] == ["Jane Smith"]
    st["submission_authorised_by"] = OWNER
    assert dashboard(st, FINISHED, gate, [])["progress"] == "Awaiting submission"
    st["submitted"] = {"pack_version": 1}
    row = dashboard(st, FINISHED, gate, [])
    assert row["readiness"] == "Submitted" and row["waiting_on"] == ["Credit Underwriter"]
    row = dashboard(st, FINISHED, gate, [], [{"status": "open", "owner": "Alex"}])
    assert row["waiting_on"] == ["Alex"] and row["progress"] == "Awaiting query response"


def test_approval_does_not_call_handoffs_complete():
    row = dashboard(APPROVED, FINISHED, None, [])
    assert row["stage"] == "Post-approval" and row["progress"] == "Pending post-approval"
    assert row["waiting_on"] == ["Jane Smith", "Operations"]
    handoffs = [dict(status="open", owner="Sam (ops1, operations)"), dict(status="in progress", owner="sam"),
                dict(status="open", owner="Mary"), dict(status="open"), dict(status="complete", owner="Bob")]
    row = dashboard(dict(APPROVED, handoffs=handoffs), FINISHED, None, [])
    assert row["waiting_on"] == ["Sam", "Mary", "Operations"]


def test_closure_checks_conditions_evidence_and_matching_terms():
    st = dict(APPROVED, credit_outcome="approved with conditions", conditions=["Insurance"],
              conditions_status=[dict(condition="Insurance", status="satisfied")],
              approved_terms={"amount": 123}, handoffs=[dict(status="closed", reason="waived")])
    assert dashboard(st, FINISHED, None, [])["progress"] == "Awaiting condition evidence"
    st["conditions_status"][0]["evidence"] = "Document"
    assert dashboard(st, FINISHED, None, [])["progress"] == "Terms need review"
    st["handoffs"][0]["approved_terms"] = st["approved_terms"]
    assert dashboard(st, FINISHED, None, []) == dict(stage="Completed", progress="Completed",
                                                     readiness="Submitted", waiting_on=[])


def test_dashboard_api_after_preparation(app):
    client = login(app, "jsmith")
    sid = open_case(client)
    wait_run(client, sid)
    row = next(c for c in client.get("/api/cases").json()["cases"] if c["sid"] == sid)
    assert row["progress"] == "Awaiting human action"
    assert row["stage"] == "Human review" and row["readiness"] == "Blocked"
    assert "Onboarding Analyst" in row["waiting_on"]
    assert len(row["waiting_on"]) == len(set(row["waiting_on"]))

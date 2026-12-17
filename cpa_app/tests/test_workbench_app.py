"""Workbench JSON API with the scripted agent mesh: sign-in, cases, documents, background runs,
every human gate with role and prerequisite checks, Credit, handoffs, queue and audit."""
import hashlib
import json
import time

import pytest
from fastapi.testclient import TestClient
from google.adk.sessions import InMemorySessionService
from itsdangerous import TimestampSigner
from sqlalchemy import select

from cpa_agents.mesh.orchestrator import build_workflows
from cpa_agents.store import get_store
from cpa_agents.store.replay import replay
from cpa_agents.store.schema import documents
from fakes import factory
from test_mesh import REQUEST, SCRIPTS
from workbench import users as U
from workbench.app import create_app

PW = "workbench pass 1"
PEOPLE = {"jsmith": ("Jane Smith", "account_manager"), "bjones": ("Bob Jones", "account_manager"),
          "fc7": ("Analyst Seven", "financial_crime_analyst"), "ob4": ("Onboarding Four", "onboarding_analyst"),
          "pc2": ("Pricing Committee", "pricing_authority"), "uw3": ("Credit Underwriter", "credit_underwriter"),
          "ops1": ("Ops One", "operations"), "aud": ("Audit Person", "auditor")}
WB_SCRIPTS = {**SCRIPTS, "post_approval_agent": [("initiate_handoffs", {})]}


@pytest.fixture
def app(store, tmp_path, monkeypatch):
    import workbench.app as wa
    monkeypatch.setattr(wa, "UPLOADS", tmp_path / "uploads")
    for u, (name, role) in PEOPLE.items():
        U.add_user(u, name, [role], PW)
    return create_app(workflows=build_workflows(llm=factory(WB_SCRIPTS)), sessions=InMemorySessionService(),
                      secret="test-secret")


def login(app, username):
    c = TestClient(app)
    c.__enter__()
    r = c.post("/api/login", json={"username": username, "password": PW})
    assert r.status_code == 200, r.text
    return c


def wait_run(c, sid, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        s = c.get(f"/api/cases/{sid}/status").json()
        if s["state"] in ("finished", "failed"):
            return s
        time.sleep(0.2)
    raise AssertionError("run did not finish")


def open_case(c, files=None, run=True):
    r = c.post("/api/cases", data={"request_text": REQUEST, "run_now": "true" if run else "false"}, files=files or [])
    assert r.status_code == 200, r.text
    return r.json()["sid"]


def detail(c, sid):
    return c.get(f"/api/cases/{sid}").json()


def act(c, sid, action, **body):
    return c.post(f"/api/cases/{sid}/act/{action}", json=body)


# ---------- sign-in ----------
def test_login_me_logout_and_protected_api(app):
    c = TestClient(app)
    assert c.get("/api/cases").status_code == 401
    r = c.post("/api/login", json={"username": "jsmith", "password": "bad"})
    assert r.status_code == 401 and r.json()["error"] == "Wrong username or password."
    c = login(app, "jsmith")
    me = c.get("/api/me").json()
    assert me["user"]["display_name"] == "Jane Smith" and me["can"]["create_case"] and "auditor" in me["roles"]
    c.post("/api/logout")
    assert c.get("/api/me").status_code == 401
    actions = [e["action"] for e in get_store().events("workbench")]
    assert actions.count("access_denied") == 1 and "signed_in" in actions and "signed_out" in actions


def test_expired_and_tampered_cookies_rejected(app, monkeypatch):
    old = TimestampSigner("test-secret", salt="cpa-workbench")
    monkeypatch.setattr(old, "get_timestamp", lambda: int(time.time()) - 9 * 3600)
    c = TestClient(app)
    c.cookies.set("cpa_wb", old.sign("jsmith").decode())
    assert c.get("/api/me").status_code == 401
    c.cookies.set("cpa_wb", "jsmith.tampered.sig")
    assert c.get("/api/me").status_code == 401


def test_denied_action_is_audited(app):
    r = login(app, "uw3").post("/api/cases", data={"request_text": "x"})
    assert r.status_code == 403 and r.json()["action"]
    assert any(e["action"] == "access_denied" and e["detail"]["action"] == "create_case"
               for e in get_store().events("workbench"))


# ---------- cases and documents ----------
def test_new_case_with_upload_and_type_limit(app):
    c = login(app, "jsmith")
    bad = c.post("/api/cases", data={"request_text": REQUEST}, files=[("files", ("run.exe", b"MZ", "application/x"))])
    assert bad.status_code == 400 and "not allowed" in bad.json()["error"]
    sid = open_case(c, files=[("files", ("accounts.txt", b"FY2025 turnover 15,000,000", "text/plain"))], run=False)
    with get_store().engine.connect() as conn:
        row = conn.execute(select(documents).where(documents.c.session_id == sid)).mappings().first()
    assert row["sha256"] == hashlib.sha256(b"FY2025 turnover 15,000,000").hexdigest()
    assert row["uploaded_by"].startswith("Jane Smith")
    d = detail(c, sid)
    assert d["state"]["documents"][0]["filename"] == "accounts.txt" and d["request_text"] == REQUEST
    assert [x["sid"] for x in c.get("/api/cases").json()["cases"]] == [sid]
    assert c.post(f"/api/cases/{sid}/upload", files=[("files", ("more.csv", b"a,b", "text/csv"))]).json()["ok"]
    assert len(detail(c, sid)["state"]["documents"]) == 2


# ---------- background runs and live stream ----------
def test_preparation_runs_in_background_and_status_reports(app):
    c = login(app, "jsmith")
    sid = open_case(c)
    assert c.post(f"/api/cases/{sid}/run/preparation").status_code in (200, 409)   # second start refused while running
    s = wait_run(c, sid)
    assert s["state"] == "finished" and "pack_validation_agent" in s["agents_completed"]
    d = detail(c, sid)
    assert d["state"]["case_id"].startswith("CASE-") and d["gate"]["result"] == "BLOCK"
    assert any("pricing and terms authorisation missing" in g["reason"] for g in d["gate"]["gaps"])
    assert d["permissions"]["review_section"]["allowed"] and not d["permissions"]["disposition_hit"]["allowed"]


def test_stream_requires_sign_in(app):
    assert TestClient(app).get("/api/cases/x/stream").status_code == 401


# ---------- every role through a full case ----------
def test_full_case_through_every_role(app):
    am = login(app, "jsmith")
    sid = open_case(am)
    wait_run(am, sid)
    uw, other = login(app, "uw3"), login(app, "bjones")
    d = detail(am, sid)
    p = d["prereq"]["sec:business_background"]
    r = act(uw, sid, "review_section", section="business_background", decision="accept", _prereq=p)
    assert r.status_code == 403
    assert "BR-E01" in act(other, sid, "authorise_submission", _prereq="x").json()["error"]
    r = act(am, sid, "review_section", section="business_background", decision="accept", _prereq="stale")
    assert r.status_code == 400 and "ARCH-H09" in r.json()["error"]
    assert any(e["action"] == "process_failure" for e in get_store().events(sid))

    assert act(login(app, "ob4"), sid, "record_cra", outcome="medium", basis="clean history").json()["ok"]
    for name in ("business_background", "management_assessment", "conduct_performance", "security_review"):
        r = act(am, sid, "review_section", section=name, decision="accept", _prereq=detail(am, sid)["prereq"][f"sec:{name}"])
        assert r.json()["ok"], r.text
    pc = login(app, "pc2")
    assert act(pc, sid, "authorise_pricing", _prereq=detail(pc, sid)["prereq"]["pricing"]).json()["ok"]
    r = act(am, sid, "authorise_submission", _prereq=detail(am, sid)["prereq"]["submission"])
    assert r.json()["ok"], r.text
    assert am.post(f"/api/cases/{sid}/run/submission").json()["ok"]
    wait_run(am, sid)
    d = detail(am, sid)
    assert d["state"]["submitted"]["pack_version"] == 1 and [p["version"] for p in d["packs"]] == [1]

    assert act(uw, sid, "raise_query", text="Explain stock turn").json()["ok"]
    qid = detail(am, sid)["queries"][0]["id"]
    r = act(am, sid, "resolve_query", query_id=qid, resolution="commentary added", pack_changed=True)
    assert "pack version 2" in r.json()["message"]
    cr_before = detail(am, sid)["state"].get("credit_reference")
    assert act(uw, sid, "record_outcome", outcome="approved with conditions", reference="CR-1",
               conditions="stock audit before first drawdown").json()["ok"]
    after = detail(am, sid)["state"]
    assert after["credit_decision_reference"] == "CR-1" and after.get("credit_reference") == cr_before
    assert am.post(f"/api/cases/{sid}/run/post_approval").json()["ok"]
    wait_run(am, sid)
    ops = login(app, "ops1")
    assert act(ops, sid, "update_handoff", kind="handoff", idx=0, status="complete").json()["ok"]
    assert "BR-P08" in act(ops, sid, "update_handoff", kind="condition", idx=0, evidence="").json()["error"]
    assert act(ops, sid, "update_handoff", kind="condition", idx=0, evidence="audit report 12").json()["ok"]

    assert any("Handoff" in i["item"] for i in ops.get("/api/queue").json()["items"])
    case_id = get_store().case_for_session(sid)
    out = replay(case_id)
    humans = {e["actor"] for e in out["events"] if e["actor_type"] == "human"}
    for name in ("Jane Smith (jsmith", "Onboarding Four (ob4", "Pricing Committee (pc2", "Credit Underwriter (uw3",
                 "Ops One (ops1"):
        assert any(h.startswith(name) for h in humans), name
    assert out["chains"][sid]["ok"] and [v["version"] for v in get_store().pack_versions(case_id)] == [1, 2]
    a = login(app, "aud").get(f"/api/cases/{sid}/audit").json()
    assert a["chain"]["ok"] and len(a["events"]) > 50


def test_hit_disposition_and_discrepancy(app):
    am = login(app, "jsmith")
    sid = open_case(am, run=False)
    from cpa_agents.store.runtime import record_human_decision

    async def seed():
        await record_human_decision(app.state.sessions, "cpa", "workbench", sid, "seed", {
            "case_id": "CASE-T", "owner": "Jane Smith",
            "parties": [{"party_id": "P-1", "name": "Hit Test Person", "roles": ["director"], "individual": True}],
            "hits_open": [{"party_id": "P-1", "party_name": "Hit Test Person", "check": "sanctions",
                           "result": "potential_match"}],
            "registry_discrepancies": [{"field": "director", "issue": "on registry but not supplied", "resolved_by": None}]},
            "seed")
    with TestClient(app) as tc:
        tc.portal.call(seed)
    fc = login(app, "fc7")
    p = detail(fc, sid)["prereq"]["hit:0"]
    assert "REQ-032" in act(fc, sid, "disposition_hit", idx=0, disposition="false positive", rationale="", _prereq=p).json()["error"]
    assert act(fc, sid, "disposition_hit", idx=0, disposition="false positive", rationale="DOB differs", _prereq=p).json()["ok"]
    d = detail(am, sid)
    assert d["state"]["hits_open"] == [] and d["state"]["hit_dispositions"][0]["party_id"] == "P-1"
    assert [p["party_id"] for p in d["parties"]] == ["P-0", "P-1"]
    assert act(am, sid, "resolve_discrepancy", idx=0, resolution="director resigned",
               _prereq=detail(am, sid)["prereq"]["disc:0"]).status_code == 403
    ob = login(app, "ob4")
    r = act(ob, sid, "resolve_discrepancy", idx=0, resolution="director resigned", _prereq=detail(ob, sid)["prereq"]["disc:0"])
    assert r.json()["ok"] and detail(am, sid)["state"]["registry_discrepancies"][0]["resolved_by"].startswith("Onboarding Four")


def _seed_namesakes(app, sid, dob2=None):
    from cpa_agents.store.runtime import record_human_decision
    smith = lambda pid, **kw: {"party_id": pid, "name": "John Smith", "roles": ["director"], "individual": True, **kw}

    async def seed():
        await record_human_decision(app.state.sessions, "cpa", "workbench", sid, "seed", {
            "case_id": "CASE-D", "owner": "Jane Smith",
            "parties": [smith("P-1", dob="1958-04"), smith("P-2", roles=["shareholder"], pct=60,
                                                           **({"dob": dob2} if dob2 else {}))],
            "checks": [{"party_id": "P-2", "party_name": "John Smith", "check": "kyc", "result": "clear"}],
            "possible_duplicates": [{"id": "D-1", "party_ids": ["P-1", "P-2"], "name": "John Smith",
                                     "resolved_by": None}]}, "seed")
    with TestClient(app) as tc:
        tc.portal.call(seed)


def test_owner_resolves_possible_duplicate_by_merge(app):
    am = login(app, "jsmith")
    sid = open_case(am, run=False)
    _seed_namesakes(app, sid)
    p = detail(am, sid)["prereq"]["dup:0"]
    assert "reason" in act(am, sid, "resolve_duplicate_party", idx=0, outcome="merge", reason="", _prereq=p).json()["error"]
    r = act(am, sid, "resolve_duplicate_party", idx=0, outcome="merge", reason="same passport", _prereq=p)
    assert r.json()["ok"], r.text
    st = detail(am, sid)["state"]
    assert [x["party_id"] for x in st["parties"]] == ["P-1"] and st["parties"][0]["roles"] == ["director", "shareholder"]
    assert st["checks"][0]["party_id"] == "P-1"
    assert st["possible_duplicates"][0]["outcome"] == "merge" and st["possible_duplicates"][0]["resolved_by"]
    ev = [e for e in get_store().events(sid) if e["action"] == "human_decision"][-1]
    assert "P-1/P-2" in ev["detail"]["label"] and ev["actor"].startswith("Jane Smith")
    r = act(am, sid, "resolve_duplicate_party", idx=0, outcome="distinct", reason="x",
            _prereq=detail(am, sid)["prereq"]["dup:0"])
    assert "already resolved" in r.json()["error"]


def test_merge_with_conflicting_dob_refused_and_distinct_allowed(app):
    am = login(app, "jsmith")
    sid = open_case(am, run=False)
    _seed_namesakes(app, sid, dob2="1989-11")
    p = detail(am, sid)["prereq"]["dup:0"]
    assert "dob" in act(am, sid, "resolve_duplicate_party", idx=0, outcome="merge", reason="r", _prereq=p).json()["error"]
    r = act(am, sid, "resolve_duplicate_party", idx=0, outcome="distinct", reason="different DOBs", _prereq=p)
    assert r.json()["ok"] and len(detail(am, sid)["state"]["parties"]) == 2


WRONG_ROLE = {"disposition_hit": "jsmith", "record_cra": "jsmith", "record_manual_check": "pc2",
              "resolve_discrepancy": "fc7", "review_section": "pc2", "authorise_pricing": "jsmith",
              "authorise_exception": "jsmith", "authorise_submission": "fc7", "add_note": "ops1",
              "raise_query": "jsmith", "record_outcome": "jsmith", "resolve_query": "uw3", "update_handoff": "jsmith",
              "explain_difference": "fc7", "resolve_duplicate_party": "fc7",
              "record_credit_report": "fc7", "record_registry_verification": "jsmith", "record_consent": "ob4"}


@pytest.mark.parametrize("action,who", list(WRONG_ROLE.items()))
def test_every_gate_action_refuses_the_wrong_role(app, action, who):
    sid = open_case(login(app, "jsmith"), run=False)
    r = act(login(app, who), sid, action, idx=0, section="x", _prereq="x")
    assert r.status_code == 403 and r.json()["error"]
    assert any(e["action"] == "access_denied" and e["detail"]["action"] == action for e in get_store().events(sid))


def test_manual_check_exception_and_note(app):
    sid = open_case(login(app, "jsmith"), run=False)
    ob = login(app, "ob4")
    assert "REQ-035" in act(ob, sid, "record_manual_check", party_id="P-0", check="aml").json()["error"]
    r = act(ob, sid, "record_manual_check", party_id="Acme", check="aml", result="clear", tool_used="manual register",
            evidence_ref="file 9")
    assert r.status_code == 400 and "unknown party" in r.json()["error"]            # names are not party IDs
    assert act(ob, sid, "record_manual_check", party_id="P-0", check="aml", result="clear", tool_used="manual register",
               evidence_ref="file 9").json()["ok"]
    fc = login(app, "fc7")
    assert "BR-E04" in act(fc, sid, "authorise_exception", rule="R2").json()["error"]
    assert act(fc, sid, "authorise_exception", rule="R2", item="P-0/kyc", reason="group KYC on file").json()["ok"]
    assert act(login(app, "jsmith"), sid, "add_note", text="Call with dealer", participants="A. Director").json()["ok"]
    st = detail(ob, sid)["state"]
    assert st["checks"][0]["party_id"] == "P-0" and st["checks"][0]["manual"] and st["exceptions"][0]["approved_by"].startswith("Analyst Seven") and st["notes"]


def test_record_credit_report_from_an_uploaded_document(app):
    am = login(app, "jsmith")
    sid = open_case(am, files=[("files", ("experian_report.pdf", b"%PDF-1.4 fake", "application/pdf"))], run=False)
    doc = detail(am, sid)["state"]["documents"][0]
    base = dict(doc_id=doc["doc_id"], provider="Experian", report_date="2026-11-30", result="Score 82, low risk")
    assert "missing result" in act(am, sid, "record_credit_report", **{**base, "result": ""}).json()["error"]
    assert "upload the credit report" in act(am, sid, "record_credit_report", **{**base, "doc_id": "doc-x"}).json()["error"]
    assert "YYYY-MM-DD" in act(am, sid, "record_credit_report", **{**base, "report_date": "30/11/2026"}).json()["error"]
    assert "future" in act(am, sid, "record_credit_report", **{**base, "report_date": "2999-01-01"}).json()["error"]
    assert "needs the role" in act(login(app, "uw3"), sid, "record_credit_report", **base).json()["error"]
    assert act(am, sid, "record_credit_report", **base).json()["ok"]
    cr = detail(am, sid)["state"]["credit_reference"]
    assert cr["basis"] == "manual_report" and cr["as_at"] == "2026-11-30" and cr["provider"] == "Experian"
    assert cr["document"] == {k: doc[k] for k in ("doc_id", "filename", "sha256")}
    assert cr["recorded_by"].startswith("Jane Smith")
    assert any(e["action"] == "human_decision" or "credit report recorded" in str(e.get("detail"))
               for e in get_store().events(sid))


def _case_with_doc(app, name="ch_extract.pdf"):
    am = login(app, "jsmith")
    sid = open_case(am, files=[("files", (name, b"%PDF-1.4 fake", "application/pdf"))], run=False)
    return am, sid, detail(am, sid)["state"]["documents"][0]


def test_record_registry_verification(app):
    am, sid, doc = _case_with_doc(app)
    ob = login(app, "ob4")
    base = dict(doc_id=doc["doc_id"], source="Companies House web service", checked_date="2026-12-01",
                outcome="matches supplied details", details="name, number, status, 2 directors, 1 PSC checked")
    assert "missing details" in act(ob, sid, "record_registry_verification", **{**base, "details": ""}).json()["error"]
    assert "outcome must be one of" in act(ob, sid, "record_registry_verification", **{**base, "outcome": "ok"}).json()["error"]
    assert "upload the registry evidence" in act(ob, sid, "record_registry_verification",
                                                 **{**base, "doc_id": "doc-x"}).json()["error"]
    assert "future" in act(ob, sid, "record_registry_verification", **{**base, "checked_date": "2999-01-01"}).json()["error"]
    assert act(ob, sid, "record_registry_verification", **base).json()["ok"]
    rv = detail(ob, sid)["state"]["registry_verification"]
    assert rv["basis"] == "manual_verification" and rv["as_at"] == "2026-12-01" and rv["outcome"] == base["outcome"]
    assert rv["document"]["sha256"] == doc["sha256"] and rv["recorded_by"].startswith("Onboarding Four")
    assert any("registry verification recorded" in str(e.get("detail")) or e["action"] == "human_decision"
               for e in get_store().events(sid))


def test_record_consent_adds_one_item(app):
    am, sid, doc = _case_with_doc(app, "application_form.pdf")
    assert "missing consent_date" in act(am, sid, "record_consent", doc_id=doc["doc_id"]).json()["error"]
    assert act(am, sid, "record_consent", doc_id=doc["doc_id"], consent_date="2026-11-03").json()["ok"]
    items = detail(am, sid)["state"]["info_items"]
    consent = [i for i in items if i["info_class"] == "consent"]
    assert len(consent) == 1 and consent[0]["source"] == "application_form.pdf" and consent[0]["doc_id"] == doc["doc_id"]


def test_consent_after_a_run_duplicates_nothing(app):
    am = login(app, "jsmith")
    sid = open_case(am, files=[("files", ("form.pdf", b"%PDF-1.4 fake", "application/pdf"))])
    wait_run(am, sid)
    st = detail(am, sid)["state"]
    before = [json.dumps(i, sort_keys=True) for i in st.get("info_items") or []]
    assert act(am, sid, "record_consent", doc_id=st["documents"][0]["doc_id"], consent_date="2026-11-03").json()["ok"]
    after = [json.dumps(i, sort_keys=True) for i in detail(am, sid)["state"]["info_items"]]
    assert after[:len(before)] == before and len(after) == len(before) + 1
    assert all(after.count(x) == before.count(x) for x in before)


def test_queue_shows_each_role_its_own_items(app):
    am = login(app, "jsmith")
    sid = open_case(am)
    wait_run(am, sid)
    items = lambda u: [i["item"] for i in login(app, u).get("/api/queue").json()["items"]]
    assert "Review section business background" in items("jsmith")
    assert "Record the CRA outcome" in items("ob4")
    assert "Record the CRA outcome" in items("fc7")
    assert "Authorise pricing and terms" in items("pc2")
    assert items("ops1") == [] and not any("Review section" in i for i in items("pc2"))


def test_spa_fallback_and_unknown_api(app):
    c = TestClient(app)
    assert c.get("/api/nope").status_code in (401, 404)
    r = c.get("/cases/abc")
    assert r.status_code in (200, 503)            # index.html once built; 503 with build instructions before


def test_samples_list_and_open(app):
    am = login(app, "jsmith")
    samples = am.get("/api/samples").json()["samples"]
    names = [s["name"] for s in samples]
    assert {"01-acme-motors-increase", "02-brightway-cars-new-dealer", "03-vertu-motors-live-demo"} <= set(names)
    acme = next(s for s in samples if s["name"] == "01-acme-motors-increase")
    assert "application_form.docx" in acme["documents"] and "request.txt" not in acme["documents"]
    bright = next(s for s in samples if s["name"].startswith("02"))
    assert bright["expect"] and "README.txt" not in bright["documents"]
    assert login(app, "uw3").post("/api/samples/01-acme-motors-increase/open").status_code == 403
    assert am.post("/api/samples/nope/open").status_code == 404
    sid = am.post("/api/samples/01-acme-motors-increase/open").json()["sid"]
    wait_run(am, sid)
    d = detail(am, sid)
    assert len(d["state"]["documents"]) == 6 and "Acme Motors Ltd" in d["request_text"]      # incl. the iXBRL filing
    assert d["state"]["case_id"].startswith("CASE-")


def test_onboarding_analyst_three_mode_discrepancy_resolution_and_auto_screening(app):
    from cpa_agents.store.runtime import record_human_decision

    U.add_user("wm1", "Wholesale One", ["wholesale_manager"], PW)
    am = login(app, "jsmith")
    wm = login(app, "wm1")
    ob = login(app, "ob4")
    sid = open_case(am, run=False)

    async def seed():
        await record_human_decision(app.state.sessions, "cpa", "workbench", sid, "seed", {
            "case_id": "CASE-3M",
            "owner": "Jane Smith",
            "checklist": {"checks": "R", "media": "R", "cra": "R"},
            "registry_record": {
                "provider": "Companies House",
                "status": "active",
                "entity": {"name": "Vertu Motors plc", "registered_number": "05984855"},
                "officers": [
                    {"name": "Robert Thomas Forrester", "officer_id": "CH-RF-1", "dob": "1966-02",
                     "nationality": "British", "role": "director"},
                ],
            },
            "parties": [
                {"party_id": "P-1", "name": "Robbert Forester", "roles": ["director"], "individual": True,
                 "source": "form", "name_resolved": False},
                {"party_id": "P-2", "name": "Minority Holder", "roles": ["shareholder"], "pct": 10,
                 "individual": True, "source": "form", "name_resolved": False},
                {"party_id": "P-3", "name": "Listed In Error", "roles": ["director"], "individual": True,
                 "source": "form", "name_resolved": False},
            ],
            "registry_discrepancies": [
                {
                    "field": "director",
                    "supplied": "Robbert Forester",
                    "registry": "Robert Thomas Forrester",
                    "issue": "potential name match on registry (Robert Thomas Forrester): confirm official full name",
                    "party_id": "P-1",
                    "officer_id": "CH-RF-1",
                    "candidate_records": [
                        {"name": "Robert Thomas Forrester", "officer_id": "CH-RF-1", "dob": "1966-02",
                         "nationality": "British", "role": "director"},
                    ],
                    "resolved_by": None,
                },
                {
                    "field": "shareholder",
                    "supplied": "Minority Holder",
                    "registry": None,
                    "issue": "supplied but not on registry",
                    "party_id": "P-2",
                    "officer_id": None,
                    "resolved_by": None,
                },
                {
                    "field": "director",
                    "supplied": "Listed In Error",
                    "registry": None,
                    "issue": "supplied but not on registry",
                    "party_id": "P-3",
                    "officer_id": None,
                    "resolved_by": None,
                },
            ],
        }, "seed")

    with TestClient(app) as tc:
        tc.portal.call(seed)

    # Discrepancies route to Onboarding Analyst's queue, never Account Manager's queue
    ob_queue = [i["item"] for i in ob.get("/api/queue").json()["items"]]
    am_queue = [i["item"] for i in am.get("/api/queue").json()["items"]]
    assert any("Resolve registry discrepancy" in i for i in ob_queue)
    assert not any("Resolve registry discrepancy" in i for i in am_queue)

    # Both Account Manager and Wholesale Manager are strictly refused (HTTP 403 + access_denied)
    prereq0 = detail(ob, sid)["prereq"]["disc:0"]
    assert act(am, sid, "resolve_discrepancy", idx=0, mode="adopt_ch", resolution="ok", _prereq=prereq0).status_code == 403
    assert act(wm, sid, "resolve_discrepancy", idx=0, mode="adopt_ch", resolution="ok", _prereq=prereq0).status_code == 403

    # Mode A (adopt_ch): copies read-only Companies House fields, preserves alias, and auto-screens immediately
    r_a = act(ob, sid, "resolve_discrepancy", idx=0, mode="adopt_ch", candidate_idx=0,
              resolution="Confirmed against Companies House appointment", _prereq=prereq0)
    assert r_a.json()["ok"], r_a.text
    d_after_a = detail(ob, sid)
    p1 = next(p for p in d_after_a["state"]["parties"] if p["party_id"] == "P-1")
    assert p1["name"] == "Robert Thomas Forrester" and p1["dob"] == "1966-02"
    assert p1["nationality"] == "British" and p1["ch_officer_id"] == "CH-RF-1"
    assert p1["aliases"] == ["Robbert Forester"] and p1["name_resolved"] is True
    p1_checks = {c["check"]: c for c in d_after_a["state"]["checks"] if c["party_id"] == "P-1"}
    assert "sanctions" in p1_checks and "adverse_media" in p1_checks
    assert p1_checks["sanctions"]["screened_name"] == "Robert Thomas Forrester"

    # Mode B (manual_evidence): refuses without documentary evidence_ref, succeeds with evidence & auto-screens
    prereq1 = detail(ob, sid)["prereq"]["disc:1"]
    r_b_fail = act(ob, sid, "resolve_discrepancy", idx=1, mode="manual_evidence",
                   official_name="Minority Holder Legal", evidence_ref="", resolution="verified", _prereq=prereq1)
    assert r_b_fail.status_code == 400 and "evidence" in r_b_fail.json()["error"].lower()
    r_b = act(ob, sid, "resolve_discrepancy", idx=1, mode="manual_evidence",
              official_name="Minority Holder Legal", dob="1988-07", nationality="British",
              evidence_ref="Passport scan doc-2 p.1", resolution="Minority <25% owner verified via passport",
              _prereq=prereq1)
    assert r_b.json()["ok"], r_b.text
    d_after_b = detail(ob, sid)
    p2_checks = {c["check"]: c for c in d_after_b["state"]["checks"] if c["party_id"] == "P-2"}
    assert "sanctions" in p2_checks and "adverse_media" in p2_checks

    # Mode C (dismiss): excludes non-party from mandatory check register lines
    prereq2 = detail(ob, sid)["prereq"]["disc:2"]
    r_c = act(ob, sid, "resolve_discrepancy", idx=2, mode="dismiss",
              resolution="Resigned in 2021, listed on dealer form by mistake", _prereq=prereq2)
    assert r_c.json()["ok"], r_c.text
    d_final = detail(ob, sid)
    reg_parties = {line["party_id"] for line in d_final["gate"]["check_register"]}
    assert "P-1" in reg_parties and "P-2" in reg_parties and "P-3" not in reg_parties


# ---------- opening documents and pack versions ----------
def test_case_document_opens_and_untrusted_types_download(app):
    c = login(app, "jsmith")
    sid = open_case(c, files=[("files", ("accounts.txt", b"FY2025 turnover 15,000,000", "text/plain"))], run=False)
    up = c.post(f"/api/cases/{sid}/upload", files=[("files", ("page.html", b"<script>alert(1)</script>", "text/html"))]).json()
    assert [d["filename"] for d in up["documents"]] == ["page.html"]
    docs = {d["filename"]: d["doc_id"] for d in detail(c, sid)["state"]["documents"]}
    r = login(app, "aud").get(f"/api/cases/{sid}/documents/{docs['accounts.txt']}")   # any role may read evidence
    assert r.status_code == 200 and r.content == b"FY2025 turnover 15,000,000"
    assert r.headers["content-disposition"].startswith("inline") and r.headers["content-security-policy"] == "sandbox"
    h = c.get(f"/api/cases/{sid}/documents/{docs['page.html']}")
    assert h.headers["content-disposition"].startswith("attachment")
    assert h.headers["content-type"] == "application/octet-stream" and h.headers["x-content-type-options"] == "nosniff"
    assert c.get(f"/api/cases/{sid}/documents/doc-nope").status_code == 404
    assert TestClient(app).get(f"/api/cases/{sid}/documents/{docs['accounts.txt']}").status_code == 401


def test_pack_version_opens_as_stored(app):
    am = login(app, "jsmith")
    sid = open_case(am)
    wait_run(am, sid)
    assert am.get(f"/api/cases/{sid}/packs/1").status_code == 404          # nothing submitted yet
    case_id = get_store().case_for_session(sid)
    get_store().create_pack_version(case_id, {"sections": {"a": "b"}}, "Jane Smith", "test")
    p = am.get(f"/api/cases/{sid}/packs/1").json()
    assert p["version"] == 1 and p["content"] == {"sections": {"a": "b"}} and len(p["sha256"]) == 64


def test_rejecting_a_section_needs_a_reason(app):
    am = login(app, "jsmith")
    sid = open_case(am)
    wait_run(am, sid)
    p = detail(am, sid)["prereq"]["sec:business_background"]
    r = act(am, sid, "review_section", section="business_background", decision="reject", _prereq=p)
    assert r.status_code == 400 and "reason" in r.json()["error"]
    r = act(am, sid, "review_section", section="business_background", decision="reject", reason="figures out of date",
            _prereq=p)
    assert r.json()["ok"], r.text
    st = detail(am, sid)["state"]
    assert "business_background" not in st["sections"]
    assert st["rejected_sections"][-1]["reason"] == "figures out of date"


def test_queue_items_carry_the_case_opening_date(app):
    am = login(app, "jsmith")
    sid = open_case(am)
    wait_run(am, sid)
    items = am.get("/api/queue").json()["items"]
    assert items and all(i["created"] for i in items if i["sid"] == sid)

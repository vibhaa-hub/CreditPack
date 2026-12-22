"""Twelve DT-1 acceptance cases. Source packs and dates exist only in the isolated test store."""
import asyncio
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

import pytest

from cpa_agents.rules import applicability as dt, checks
from cpa_agents.rules.gate import evaluate
from cpa_agents.rules.policy import Policy, load_policy
from cpa_agents.store.pack import assemble_pack
from cpa_agents.tools import assembly, diligence, intake
from conftest import fake_ctx
from workbench.gates import Gates, prerequisites, prereq_hash

DAYS = dict(entity_verification=7, party_verification=7, registry_result=90, kyc=365, aml=180, sanctions_screening=30, idv_result=365,
            adverse_media=30, cra=180, financial_statements=365, credit_reference_result=90)
POLICY = Policy("test-only", {"validity_days": DAYS})
TODAY = date.today().isoformat()
SAMPLES = Path(__file__).parents[1] / "samples"


def ago(days):
    return (date.today() - timedelta(days=days)).isoformat()


def case(kind):
    north = kind == "new franchise application"
    number = "08765432" if north else "01234567"
    state = dict(case_types=[kind], case_id="current", dealer_name="Northfield Automotive Ltd" if north else "Acme Motors Ltd",
                 registered_number=number, owner="Jane Smith",
                 registry_record=dict(entity=dict(registered_number=number), provider="Companies House",
                                      retrieved=TODAY, status="active"),
                 parties=[dict(party_id="P-1", name="M. Patel" if north else "A. Director",
                               ch_officer_id="CH-OF-2001" if north else "CH-OF-1001",
                               dob="1980-02" if north else "1975-06", individual=True, pct=100, roles=["director", "shareholder"])])
    ctx = fake_ctx(state=state)
    intake.get_requirement_checklist(ctx)
    return ctx.state.to_dict()


def history(store, state, conditional=False):
    old = deepcopy(state)
    old.update(store.create_case("prior", old["dealer_name"], old["registered_number"], ["new dealer relationship"],
                                 "existing relationship", "Jane Smith"))
    old.update(checklist=intake.DT1["new dealer relationship"], case_types=["new dealer relationship"],
               lending_request=dict(facility_type="wholesale", amount=5500000, terms="12 months", pricing="6%"),
               pricing_authorised_by="Pricing", measures={"gearing": 1.5},
               info_items=[dict(info_class=k, source="application", as_at=ago(10)) for k in
                           ("financial", "entity", "director", "shareholder")],
               cra_recorded_by="Assessor", cra=dict(date=ago(8), basis="review", outcome="low"))
    old["checks"] = [dict(party_id=r["party_id"], check=r["check"], result="clear", performed_by="Analyst",
                          date=ago(31 if r["check"] == "sanctions" and state["case_types"] == [dt.REVIEW] else 10),
                          tool_used="provider", evidence_ref="report-1")
                     for r in checks.mandatory_register(old["checklist"], checks.parties_from_state(old))
                     if r["check"] != "cra"]
    version = store.create_pack_version(old["case_id"], assemble_pack(old), "Jane Smith", "submission")
    sub = store.record_submission(old["case_id"], version["id"], "Jane Smith", "local")
    receipt = dict(submission_id=sub, pack_version=1, sha256=version["sha256"], date=ago(5), policy_version="test")
    old.update(submitted=receipt, approved_submission=receipt, approved_terms=old["lending_request"],
               outcome_date=ago(4), outcome_recorded_by="Credit", credit_outcome="approved",
               handoffs=[dict(status="complete" if state["case_types"] == [dt.REVIEW] else "open",
                              approved_terms=old["lending_request"])])
    if conditional:
        old.update(credit_outcome="approved with conditions", conditions=["signed deed"],
                   conditions_status=[dict(condition="signed deed", status="satisfied", evidence="deed-1", by="Ops")])
    store.save_snapshot("prior", "post_approval", old)
    return old


@pytest.mark.parametrize("kind,markers,sample", [
    ("new dealer relationship", "RRRRRRRR", "02"),
    ("new franchise application", "CCCCCRRR", "05"),
    ("increased borrowing request", "CCCCCRRR", "01"),
    ("dealer acquisition", "RRRRRRRR", None),
    ("dealer disposal", "CCCCCRRR", None),
    (dt.DIRECTOR, "CRRRRCNC", "06"),
    (dt.REVIEW, "CCCRRRRC", "04"),
])
def test_01_to_07_case_types(store, kind, markers, sample, monkeypatch):
    st = case(kind)
    if sample:
        text = next(SAMPLES.glob(sample + "-*/request.txt")).read_text(encoding="utf8")
        if sample in ("04", "05", "06"):
            st.update(dealer_name="Vertu Motors plc", registered_number="05984855")
            st["registry_record"]["entity"]["registered_number"] = st["registered_number"]
        assert kind in text.lower() and st["registered_number"] in text
        st["request_text"] = text
    if sample in ("04", "05"):
        party = st["parties"][0]
        officer = dict(name=party["name"], dob=party["dob"], officer_id=party["ch_officer_id"])
        st["registry_record"]["entity"]["name"] = st["dealer_name"]
        st["registry_record"].update(retrieved=ago(6), officers=[{**officer, "role": "director"}],
                                     shareholders=[officer], directors=[party["name"]])
    old = history(store, st, conditional=sample == "05")
    if kind == dt.DIRECTOR:
        st["parties"].append(dict(party_id="P-2", name="B. Rivers", ch_officer_id="CH-OF-1002",
                                  dob="1987-04", individual=True, roles=["director"]))
    gate = evaluate(st, POLICY, TODAY)
    assessment = gate["applicability"]
    assert "".join(v["marker"][0] for v in assessment["activities"].values()) == markers
    assert assessment["source"]["case_id"] == old["case_id"]
    lines = {r["item"]: r for r in gate["check_register"]}
    assert (lines["P-1/idv"]["status"] == "complete") == (markers[0] == "C")
    assert (lines["relationship/cra"]["status"] == "complete") == (markers[3] == "C")
    assert (lines["P-1/adverse_media"]["status"] == "complete") == (markers[4] == "C" or kind == dt.DIRECTOR)
    if kind == dt.REVIEW:
        assert dt.lifecycle(old) == "completed"
        assert assessment["items"]["P-1/sanctions"]["reason"] == "expired"
        assert lines["P-1/sanctions"]["status"] == "outstanding"
    if kind == dt.DIRECTOR:
        assert lines["P-2/idv"]["status"] == "outstanding"
        assert assessment["activities"]["security"]["decision"] == "NOT_APPLICABLE"
        assert assessment["activities"]["financial"]["decision"] == "REUSE"
        monkeypatch.setattr(diligence, "policy", lambda: POLICY)
        assert diligence.sanctions_screen("P-1", fake_ctx(state=st))["status"] == "skipped"
    assert assessment["activities"]["request"]["decision"] == ("CONFIRM" if markers[-1] == "C" else "PERFORM")
    if sample in ("04", "05", "06"):
        exercise_workbench(st, sample, monkeypatch, store)


def exercise_workbench(st, sample, monkeypatch, store):
    """Open actual sample uploads through FastAPI and run the scripted agent workflow."""
    import yaml
    from google.adk.sessions import InMemorySessionService
    from cpa_agents.mesh.orchestrator import build_workflows
    from fakes import factory, _TEST_COMPANIES
    from test_workbench_app import login, detail, wait_run, PW
    from test_mesh import SCRIPTS, CHK
    from workbench import app as wa, users

    root = Path(store.engine.url.database).parent if store.engine.url.get_backend_name() == "sqlite" else None
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir=root) as scratch:
        tmp = Path(scratch)
        monkeypatch.setattr(wa, "UPLOADS", tmp / "uploads")
        policy = tmp / "demo.yaml"
        policy.write_text(yaml.safe_dump({**load_policy().data, "validity_days": DAYS, "version": "test-only"}))
        monkeypatch.setenv("CPA_POLICY_FILE", str(policy))
        users.add_user("jsmith", "Jane Smith", ["account_manager"], PW)
        scripts = deepcopy(SCRIPTS)
        number = st["registered_number"]
        scripts["intake_classifier_agent"][0][1].update(case_types=st["case_types"], dealer_name=st["dealer_name"],
                                                        registered_number=number)
        people = st["parties"]
        officers = [dict(name=p["name"], dob=p["dob"], officer_id=p["ch_officer_id"], role="director") for p in people]
        monkeypatch.setitem(_TEST_COMPANIES, number, dict(entity=dict(name=st["dealer_name"], registered_number=number),
                            directors=[p["name"] for p in people], officers=officers, status="active",
                            shareholders=[{**officers[0], "pct": 100}]))
        entity = scripts["entity_structure_agent"]
        entity[0][1].update(name=people[0]["name"], dob=people[0]["dob"])
        entity[1][1].update(name=people[0]["name"])
        entity[2][1].update(registered_number=number)
        if sample == "06":
            entity.insert(2, ("record_party", dict(name="B. Rivers", role="director", dob="1987-04", source="application")))
            scripts["dd_sanctions_agent"].append(CHK("P-2", "sanctions", "screen-2"))
            scripts["document_ingestion_agent"] = scripts["document_ingestion_agent"][:5]
        if sample != "05":
            scripts["pack_request_agent"] = []
        else:
            scripts["pack_request_agent"][0][1].update(amount=750000, terms="12 months", pricing="6% fixed")
        scripts["financial_analysis_agent"] = [("calculate_measures", {})]
        app = wa.create_app(workflows=build_workflows(llm=factory(scripts)), sessions=InMemorySessionService(), secret="test")
        client = login(app, "jsmith")
        try:
            name = next(SAMPLES.glob(sample + "-*")).name
            sid = client.post(f"/api/samples/{name}/open").json()["sid"]
            assert wait_run(client, sid)["state"] == "finished"
            result = detail(client, sid)
            assert result["state"]["case_types"] == st["case_types"]
            assert store.get_snapshot(sid)["state"]["request_text"].strip() == st["request_text"].strip()
            decision = result["state"]["applicability"]
            assert decision["source"] and decision["items"]["P-1/idv"]["decision"] == "REUSE", decision
            assert not any(r["party_id"] == "P-1" and r["check"] == "idv" for r in result["state"].get("checks", []))
            if sample == "06":
                assert "security_review" not in result["state"]["sections"]
                assert decision["items"]["P-2/idv"]["decision"] == "PERFORM"
            if sample in ("04", "05"):
                assert decision["registry"]["action"] == "REUSE"
                assert result["state"]["registry_record"]["retrieved"] == ago(6)
            if sample == "04":
                assert any(r["check"] == "sanctions" for r in result["state"]["checks"])
            assert store.verify_chain(sid)["ok"]
        finally:
            client.__exit__(None, None, None)


def test_08_lifecycle(store):
    st = case(dt.DIRECTOR)
    old = history(store, st, True)
    for delta in (dict(credit_outcome="declined"), dict(credit_outcome="referred"), dict(handoffs=[]),
                  dict(conditions_status=[]), dict(approved_submission=None),
                  dict(conditions_status=[dict(condition="signed deed", status="satisfied", evidence="")])):
        store.save_snapshot("prior", "change", {**old, **delta})
        assert dt.approved_source(st, store, TODAY) is None
    store.save_snapshot("prior", "confirmed", old)
    assert dt.approved_source(st, store, TODAY)
    store.create_pack_version(old["case_id"], assemble_pack(old), "Credit", "amendment")
    assert dt.approved_source(st, store, TODAY) is None


def test_09_expiry():
    for name, days in DAYS.items():
        for value, expected in ((ago(days), "current"), (ago(days+1), "expired"), (ago(-1), "future date"),
                                (None, "missing or invalid date"), ("bad", "missing or invalid date")):
            assert dt.validity(value, name, POLICY, TODAY) == expected
        assert dt.validity(TODAY, name, Policy("unset"), TODAY) == "validity unconfigured"


def test_10_identity(store):
    st = case(dt.DIRECTOR)
    history(store, st)
    for changes in (dict(ch_officer_id=None), dict(ch_officer_id="different"), dict(dob="1980-01"),
                    dict(name_resolved=False), dict(roles=["director"]), dict(pct=75)):
        edited = {**st, "parties": [{**st["parties"][0], **changes}]}
        assert dt.resolve(edited, POLICY, TODAY)["items"]["P-1/idv"]["decision"] == "PERFORM"
    st["parties"].append({**st["parties"][0], "party_id": "P-2"})
    assert dt.resolve(st, POLICY, TODAY)["items"]["P-2/idv"]["decision"] == "PERFORM"


def test_11_missing_history(store):
    st = case(dt.REVIEW)
    assert dt.resolve(st, POLICY, TODAY)["source"] is None
    history(store, st)
    assert dt.resolve(st, Policy("production"), TODAY)["items"]["P-1/idv"]["decision"] == "REFRESH"
    st["registered_number"] = "99999999"
    assert dt.resolve(st, POLICY, TODAY)["source"] is None


def test_12_confirmation_and_invalidation(store, monkeypatch):
    from workbench import gates
    st = case(dt.DIRECTOR)
    old = history(store, st)
    monkeypatch.setattr(gates, "load_policy", lambda: POLICY)
    monkeypatch.setattr(assembly, "policy", lambda: POLICY)
    service = Gates(None)

    async def state(sid):
        return st

    async def decide(sid, user, role, delta, label):
        st.update(delta)

    service.state, service._decide = state, decide
    user = dict(display_name="Jane Smith", roles=["account_manager"], username="jane")
    body = dict(reason="Director only", _prereq=prereq_hash(prerequisites("confirm_terms", st)))
    def confirm(who):
        return asyncio.run(service.act("current", who, "confirm_terms", body))[0]
    assert not confirm({**user, "display_name": "Someone else"})
    assert confirm(user)
    g = evaluate(st, POLICY, TODAY)
    assert g["applicability"]["activities"]["request"]["decision"] == "CONFIRMED"
    assert not any("pricing" in gap["reason"] for gap in g["gaps"])
    changed = {**st, "lending_request": dict(amount=1)}
    assert any("pricing" in gap["reason"] for gap in evaluate(changed, POLICY, TODAY)["gaps"])
    st.update(submission_authorised_by="Jane Smith", authorised_decisions=dt.fingerprint(g["applicability"]))
    later = (date.today() + timedelta(days=31)).isoformat()
    assert dt.fingerprint(dt.resolve(st, POLICY, later)) != st["authorised_decisions"]
    store.save_snapshot("prior", "revoked", {**old, "credit_outcome": "declined"})
    ctx = fake_ctx(state=st)
    assert assembly.transmit_pack(ctx)["status"] == "blocked"
    assert not ctx.state.get("submission_authorised_by")

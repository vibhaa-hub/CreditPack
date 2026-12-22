"""Regression for the actual sample 04 roster and out-of-order agent calls."""
import asyncio
from copy import deepcopy

import pytest

from cpa_agents.ldu.worker import run_step
from cpa_agents.mesh.agents import build
from cpa_agents.rules import applicability as dt
from cpa_agents.tools import entity, intake
from fakes import factory
from test_dt1 import POLICY, SAMPLES, TODAY, ago, case, history
from test_registry_reuse import INCREASE, lookups, setup_case, run


def test_review_early_and_partial_calls(store, lookups, monkeypatch):
    from cpa_agents.tools import _common
    monkeypatch.setattr(_common, "policy", lambda: POLICY)
    request = next(SAMPLES.glob("04-*/request.txt")).read_text(encoding="utf8")
    names = [line[2:].split(" (")[0] for line in request.splitlines() if line.startswith("- ")]
    assert len(names) == 7
    baseline = case(INCREASE)
    number = "05984855"
    baseline.update(dealer_name="Vertu Motors plc", registered_number=number)
    officers = [dict(name=name, role="director", dob=f"197{i}-01", officer_id=f"off-{i}", nationality="British")
                for i, name in enumerate(names)]
    baseline["registry_record"].update(entity=dict(name=baseline["dealer_name"], registered_number=number),
                                       retrieved=ago(7), officers=officers, shareholders=[], directors=names)
    baseline["parties"] = [dict(party_id=f"P-{i+2}", name=o["name"], dob=o["dob"], nationality=o["nationality"],
                                roles=["director"], individual=True, name_resolved=True, ch_officer_id=o["officer_id"])
                           for i, o in enumerate(officers)]
    history(store, baseline)
    st = case(dt.REVIEW)
    st.update(dealer_name=baseline["dealer_name"], registered_number=number, parties=[], request_text=request,
              info_items=[dict(info_class=k) for k in ("entity", "director")])
    del st["registry_record"]
    lookup = ("companies_house_lookup", dict(registered_number=number))
    calls = [lookup] + [("record_party", dict(name=name, role="director", source="request")) for name in names]
    calls.insert(3, ("compare_with_registry", {}))
    calls.insert(4, lookup)
    models = factory({"entity_structure_agent": calls})
    agents = build(llm=models)

    def step(name):
        result = asyncio.run(run_step(agents[name], "review", st, request))
        st.update(result["delta"])
        return result["output"]

    step("entity_structure_agent")  # no comparison request after the final director
    assert not lookups
    assert st["registry_decision"]["action"] == "REUSE" and st["registry_decision"]["compared"]
    assert not st["registry_discrepancies"]
    assert len(st["parties"]) == 7
    for p, off in zip(st["parties"], officers):
        assert p["name_resolved"] and p["ch_officer_id"] == off["officer_id"]
        assert p["dob"] == off["dob"] and p["nationality"] == off["nationality"]
    st["checks"] = [dict(party_id=p["party_id"], check=k, result="unavailable", manual=False,
                         evidence_ref="placeholder", performed_by="dd_identity_agent", date=TODAY)
                    for k in ("kyc", "aml", "idv") for p in st["parties"]]
    assessment = dt.resolve(st, POLICY, TODAY)
    lines = dt.register_status(st, POLICY, TODAY, assessment)
    assert sum(bool(r.get("reused")) for r in lines) == 31
    assert all(r["status"] == "complete" and r["check_date"] == ago(10) and r["evidence_ref"] == "report-1"
               for r in lines if r.get("reused"))
    assert all(assessment["activities"][k]["decision"] == "REUSE" for k in ("entity", "parties", "checks"))
    assert all(assessment["activities"][k]["decision"] == "PERFORM" for k in ("cra", "media"))
    assert len(st["checks"]) == 21
    for worker in ("dd_identity_agent", "dd_sanctions_agent"):
        assert "Reused" in step(worker)
        assert not models.made[worker].seen_instructions
    assert "done" in step("dd_adverse_media_agent")
    assert store.verify_chain("review")["ok"]


@pytest.mark.parametrize("result,manual", [("clear", True), ("unavailable", True), ("idv_failed", False),
                                           ("potential_match", False), ("expired", False)])
def test_placeholder_never_hides_current_result(store, lookups, result, manual):
    ctx, _ = setup_case(store)
    run(ctx)
    attempt = dict(party_id="P-9", check="idv", result="unavailable", manual=False)
    ctx.state["checks"] = [dict(attempt, result=result, manual=manual), attempt]
    assert dt.resolve(ctx.state, POLICY, TODAY)["items"]["P-9/idv"]["decision"] == "PERFORM"


def test_direct_defer_and_resolution(store, lookups):
    ctx, _ = setup_case(store)
    submitted = deepcopy(ctx.state["parties"])
    ctx.state["parties"] = []
    assert entity.companies_house_lookup("01234567", ctx)["status"] == "deferred"
    ctx.state["parties"] = submitted
    assert entity.compare_with_registry(ctx)["status"] == "ok" and not lookups
    ctx.state["checks"] = [dict(party_id="P-9", check="idv", result="unavailable", manual=False)]
    for by, expected in [(None, "PERFORM"), ("Analyst", "REUSE")]:
        ctx.state["registry_discrepancies"] = [dict(party_id="P-9", field="director", resolved_by=by)]
        assert dt.resolve(ctx.state, POLICY, TODAY)["items"]["P-9/idv"]["decision"] == expected
    ctx.state["hits_open"] = [dict(party_id="P-9", check="idv")]
    assert dt.resolve(ctx.state, POLICY, TODAY)["items"]["P-9/idv"]["decision"] == "PERFORM"


@pytest.mark.parametrize("kind,age,changed", [(dt.REVIEW, 8, False), (dt.REVIEW, 8, True),
                                               (dt.DIRECTOR, 6, False), (dt.DIRECTOR, 6, True)])
def test_fresh_officer_confirmation_requires_stable_identity(store, lookups, monkeypatch, kind, age, changed):
    st = case(kind)
    p = st["parties"][0]
    p.update(roles=["director"], name_resolved=True, pct=None, nationality="British")
    officer = dict(name=p["name"], dob=p["dob"], officer_id=p["ch_officer_id"], role="director", nationality="British")
    reg = st["registry_record"]
    reg["entity"]["name"] = st["dealer_name"]
    reg.update(retrieved=ago(age), officers=[officer], shareholders=[], directors=[officer["name"]])
    history(store, st)
    st.pop("registry_record")
    st["parties"] = [dict(name=p["name"], roles=["director"], individual=True, party_id="P-9", source="request")]
    if changed:
        officer["officer_id"] = "different"
    def provider(*args, **kwargs):
        lookups.append(args)
        return {"record": reg, "provider": "Companies House"}
    monkeypatch.setattr(entity.adapters, "lookup", provider)
    entity.finalize_registry(st)
    assert st["registry_decision"]["action"] == "FULL" and len(lookups) == 1
    assert bool(st["registry_discrepancies"]) == changed
    assert ("dob" in st["parties"][0]) == (not changed)
    assert dt.resolve(st, POLICY, TODAY)["items"]["P-9/idv"]["decision"] == ("PERFORM" if changed else "REUSE")


@pytest.mark.parametrize("tamper", [False, True])
def test_targeted_resolution_keeps_other_checks_only_on_intact_roster(store, lookups, monkeypatch, tamper):
    from workbench import gates
    ctx, _ = setup_case(store)
    ctx.state["parties"] = ctx.state["parties"] + [
        dict(party_id="P-10", name="B. New", roles=["director"], individual=True, source="form")]
    calls = []
    def lookup(provider, **kwargs):
        calls.append(provider)
        if provider == "companies_house":
            return dict(record=dict(officers=[
                dict(name="A. Director", officer_id="CH-OF-1001", dob="1975-06", role="director"),
                dict(name="B. New", officer_id="NEW", dob="1981-06", role="director")]))
        return dict(result="clear")
    monkeypatch.setattr(entity.adapters, "lookup", lookup)
    monkeypatch.setattr(gates, "load_policy", lambda: POLICY)
    assert run(ctx)["action"] == "TARGETED"
    st = ctx.state.to_dict()
    if tamper:
        st["parties"][0]["nationality"] = "changed"
    service = gates.Gates(None)

    async def decide(sid, user, role, delta, label):
        st.update(delta)

    service._decide = decide
    index = next(i for i, d in enumerate(st["registry_discrepancies"]) if d.get("party_id") == "P-10")
    ok, _ = asyncio.run(service._resolve_discrepancy(
        "review", dict(display_name="Analyst", username="reviewer"), "onboarding_analyst", st,
        dict(idx=index, mode="adopt_ch", resolution="confirmed against registry")))
    assert ok and calls == ["companies_house", "sanctions", "adverse_media"]
    result = dt.resolve(st, POLICY, TODAY)
    assert bool(result["registry"]["invalid"]) == tamper
    assert result["items"]["P-9/idv"]["decision"] == ("PERFORM" if tamper else "REUSE")
    assert result["items"]["P-10/idv"]["decision"] == "PERFORM"

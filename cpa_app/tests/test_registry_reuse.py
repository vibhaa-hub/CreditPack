"""Registry reuse acceptance scenarios. All stores and provider responses are isolated."""
from copy import deepcopy
from datetime import date, timedelta

import httpx
import pytest

from conftest import fake_ctx
from test_dt1 import case, history, ago, POLICY, TODAY
from cpa_agents.rules import applicability as dt
from cpa_agents.rules.gate import evaluate
from cpa_agents.rules.policy import Policy
from cpa_agents.tools import entity, intake, bureau
from cpa_agents.ldu.services.providers import companies_house, credit_reference

INCREASE = "increased borrowing request"


def setup_case(store, kind=INCREASE, age=6):
    st = case(kind)
    p = st["parties"][0]
    person = dict(name=p["name"], dob=p["dob"], officer_id=p["ch_officer_id"])
    reg = st["registry_record"]
    reg.update(retrieved=ago(age), officers=[{**person, "role": "director"}], shareholders=[{**person, "officer_id": "PSC-123"}],
               directors=[p["name"]], charges={"total": 0}, has_insolvency_history=False)
    reg["entity"].update(name=st["dealer_name"], registered_address="1 High Street, York YO1 1AA")
    old = history(store, st)
    st.pop("registry_record")
    st["parties"] = [dict(name=p["name"], party_id="P-9", individual=True, roles=p["roles"], source="form")]
    return fake_ctx(state=st), old


@pytest.fixture
def lookups(monkeypatch):
    calls = []
    def lookup(provider, **kwargs):
        calls.append((provider, kwargs))
        if provider == "credit_reference":
            return credit_reference.lookup(**kwargs)
        return dict(record=dict(entity=dict(name="Acme Motors Ltd", registered_number=kwargs["registered_number"]),
                                status="active", officers=[dict(name="A. Director", officer_id="CH-OF-1001",
                                                               dob="1975-06", role="director")],
                                directors=["A. Director"], shareholders=[]), provider="Companies House")
    monkeypatch.setattr(entity.adapters, "lookup", lookup)
    monkeypatch.setattr(entity, "policy", lambda: POLICY)
    monkeypatch.setenv("CPA_CREDIT_REFERENCE_MODE", "public_proxy")
    monkeypatch.setenv("CPA_GAZETTE_URL", "")
    return calls


def run(ctx):
    result = entity.companies_house_lookup(ctx.state["registered_number"], ctx)
    assert result["status"] == "ok"
    entity.compare_with_registry(ctx)
    return ctx.state["registry_decision"]


@pytest.mark.parametrize("kind", list(intake.DT1))
def test_01_to_07_lookup_decision(store, lookups, kind):
    ctx, old = setup_case(store, kind)
    expected = "FULL" if kind in ("new dealer relationship", "dealer acquisition", dt.DIRECTOR) else "REUSE"
    row = run(ctx)
    assert row["action"] == expected
    assert len(lookups) == int(expected == "FULL")
    if expected == "REUSE":
        assert row["source"] == old["case_id"]
        assert row["retrieved"] == ago(6) and row["compared"]
        assert not ctx.state["registry_discrepancies"]
        assert not evaluate(ctx.state.to_dict(), POLICY, TODAY)["applicability"]["registry"]["invalid"]


def test_08_missing_registration(store, lookups):
    setup_case(store)
    for sid, address, number in (("one", "1 High Street York YO1 1AA", "01234567"), ("two", "", ""),
                                 ("three", "Elsewhere", "")):
        ctx = fake_ctx(session_id=sid)
        result = intake.register_case("Acme Motors Limited", "", [INCREASE], "dealer contact", "Jane", ctx,
                                      registered_address=address)
        assert result["registered_number"] == number
        if not number:
            intake.get_requirement_checklist(ctx)
            assert entity.companies_house_lookup("", ctx)["status"] == "blocked"
            assert any("number unresolved" in g["reason"] for g in evaluate(ctx.state.to_dict(), POLICY)["gaps"])
    assert not lookups


def test_09_names_only_and_public_proxy(store, lookups, monkeypatch):
    ctx, _ = setup_case(store)
    row = run(ctx)
    assert not ctx.state["registry_discrepancies"]
    assert not lookups and "dob" in row["differences"][0]["inherited"]
    assert "dob" not in row["differences"][0]["submitted"]
    assert ctx.state["parties"][0]["dob"] == "1975-06"
    assert dt.resolve(ctx.state, POLICY, TODAY)["items"]["P-9/idv"]["decision"] == "REUSE"
    monkeypatch.setattr(companies_house, "lookup", lambda *args, **kw: pytest.fail("duplicate lookup"))
    assert bureau.credit_reference_lookup(ctx)["status"] == "blocked"
    ctx.state["info_items"] = [{"info_class": "consent"}]
    assert bureau.credit_reference_lookup(ctx)["result"]["as_at"] == ago(6)
    assert len(lookups) == 1 and "officers" not in lookups[0][1]["registry"]


def test_10_selective_changes_and_ownership(store, lookups, monkeypatch):
    ctx, _ = setup_case(store)
    base = deepcopy(ctx.state.to_dict())
    ctx.state["parties"] = ctx.state["parties"] + [dict(party_id="P-10", name="B. New", roles=["director"], individual=True)]
    assert run(ctx)["scopes"] == ["officers"]
    assert lookups[-1][1]["scopes"] == ["officers"]
    assert dt.resolve(ctx.state, POLICY, TODAY)["items"]["P-9/idv"]["decision"] == "REUSE"
    assert dt.resolve(ctx.state, POLICY, TODAY)["items"]["P-10/idv"]["decision"] == "PERFORM"
    changed = fake_ctx(state=deepcopy(base))
    changed.state["parties"] = [dict(party_id="P-10", name="B. Owner", roles=["shareholder", "ubo"], individual=True)]
    assert run(changed)["scopes"] == ["officers", "shareholders"]
    assert any("omitted" in d["result"] for d in changed.state["registry_decision"]["differences"])
    assert any(d["field"] == "ubo" for d in changed.state["registry_discrepancies"])
    urls = []
    def reply(request):
        urls.append(request.url.path)
        return httpx.Response(200, json={"items": []})
    monkeypatch.setenv("COMPANIES_HOUSE_API_KEY", "fixture")
    companies_house.refresh_lists("01234567", ["officers"], transport=httpx.MockTransport(reply))
    assert urls == ["/company/01234567/officers"]


def test_11_ambiguous_or_high_risk(store, lookups):
    ctx, _ = setup_case(store)
    high = fake_ctx(state={**deepcopy(ctx.state.to_dict()), "cra": {"outcome": "high"}})
    assert run(high)["action"] == "FULL"
    ctx.state["parties"] = ctx.state["parties"] + [dict(ctx.state["parties"][0], party_id="P-10")]
    assert run(ctx)["action"] == "FULL"
    assert all("history_fields" not in p for p in ctx.state["parties"])


def test_12_expiry_and_source_revalidation(store, lookups):
    ctx, old = setup_case(store, age=7)
    assert run(ctx)["action"] == "REUSE"
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    gate = evaluate(ctx.state.to_dict(), POLICY, tomorrow)
    assert any("expired" in gap["reason"] for gap in gate["gaps"])
    assert dt.resolve(ctx.state, Policy("unset"), TODAY)["registry"]["invalid"]
    store.save_snapshot("prior", "revocation", {**old, "credit_outcome": "declined"})
    assert dt.resolve(ctx.state, POLICY, TODAY)["registry"]["invalid"]
    assert run(ctx)["action"] == "FULL"
    assert "dob" not in ctx.state["parties"][0]

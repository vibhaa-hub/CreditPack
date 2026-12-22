"""external-adapters LDU & live zero-cost provider unit tests (mocked HTTP/XML, zero live traffic)."""
from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import fake_ctx
from cpa_agents import tools as t
from cpa_agents.ldu import services
from cpa_agents.ldu.services import adapters
from cpa_agents.ldu.services.providers import _http, adverse_media, companies_house, credit_reference, uk_sanctions
from cpa_agents.rules.policy import from_dict
from cpa_agents.rules.registry import compare_all


@pytest.fixture(autouse=True)
def fresh_buckets():
    adapters.BUCKETS.clear()
    yield
    adapters.BUCKETS.clear()


@pytest.fixture(params=["inprocess", "distributed"])
def ldu_mode(request, monkeypatch):
    monkeypatch.setenv("CPA_LDU_MODE", request.param)
    if request.param == "distributed":
        services.set_client("external-adapters", TestClient(adapters.create_service()))
    yield request.param
    services.set_client("external-adapters", None)


@pytest.fixture
def case(store):
    ctx = fake_ctx(session_id="ad-1", agent="entity_structure_agent")
    t.register_case("Acme Motors Ltd", "01234567", ["increased borrowing request"], "OEM partner", "Jane Smith", ctx)
    return ctx


def test_tools_get_the_same_results_in_both_modes(case, ldu_mode):
    assert t.companies_house_lookup("01234567", case)["record"]["provider"] == "Companies House"
    assert t.companies_house_lookup("99999999", case)["status"] == "unavailable"
    s = t.sanctions_screen("P-0", case)
    assert s["status"] == "ok" and s["result"] in ("clear", "potential_match", "confirmed_match") and s["list_version"]
    assert s["party_id"] == "P-0" and "company_number" in s["identifiers_sent"]
    assert s["provider"] == "UK Sanctions List (FCDO/OFSI)"
    m = t.adverse_media_search("P-0", case)
    assert "Google News UK RSS" in m["sources_searched"] and "STUB news index" not in m["sources_searched"]
    assert m["registered_number"] == "01234567"                              # the entity is also searched by number
    assert t.sanctions_screen("Acme Motors Ltd", case)["status"] == "error"          # names are not party IDs
    # a namesake of the listed person is told apart by date of birth; without one, a person decides
    t.record_party("Hit Test Person", "director", case, source="form", dob="1990-07")
    t.record_party("Hit Test Person", "director", case, source="form")
    r1, r2 = t.sanctions_screen("P-1", case), t.sanctions_screen("P-2", case)
    assert r1["result"] == "clear" and r1["matched_on"] == ["name", "dob differs"] and r1.get("matches") is None
    assert r2["result"] == "potential_match" and r2["matched_on"] == ["name"]
    assert "dob" in r1["identifiers_sent"] and "dob" not in r2["identifiers_sent"]
    a1 = t.adverse_media_search("P-1", case)          # news hits carry no date of birth: a person decides
    assert a1["result"] == "potential_match" and a1["matched_on"] == ["name"]
    case.state["info_items"] = [{"info_class": "consent"}]
    cr = t.credit_reference_lookup(case)
    assert cr["status"] == "ok" and "Public Registry Indicators" in cr["result"]["provider"]


def test_rate_limit_makes_excess_requests_wait_and_answers_all():
    clock = [0.0]
    b = adapters.TokenBucket(rate=5, burst=5, clock=lambda: clock[0])
    waits = [b.reserve() for _ in range(8)]                   # 8 requests at the same instant
    assert waits[:5] == [0.0] * 5                             # within the limit: no wait
    assert waits[5:] == pytest.approx([0.2, 0.4, 0.6])        # excess spaced at 5 per second
    assert b.waited == 3


def test_provider_limit_from_environment_applies_across_callers(monkeypatch):
    monkeypatch.setenv("CPA_ADAPTER_COMPANIES_HOUSE_RATE", "1000")
    assert adapters.bucket("companies_house").rate == 1000
    assert adapters.bucket("sanctions").rate == 10            # default


def test_service_rate_limits_and_returns_every_result(monkeypatch):
    monkeypatch.setenv("CPA_ADAPTER_SANCTIONS_RATE", "5")
    c = TestClient(adapters.create_service())
    results = [c.post("/lookup/sanctions", json={"party": {"name": f"Party {i}"}}).json() for i in range(8)]
    assert len(results) == 8 and all(r["provider"] == "UK Sanctions List (FCDO/OFSI)" for r in results)
    assert all(r["identifiers_sent"] == ["name"] for r in results)
    assert adapters.bucket("sanctions").waited >= 2           # requests over the burst of 5 waited for a token
    assert c.post("/lookup/nope", json={}).status_code == 404
    assert c.get("/health").json()["providers"] == ["adverse_media", "companies_house", "credit_reference", "sanctions"]


def test_cache_dir_and_name_psc_helpers(tmp_path):
    blocked_file = tmp_path / "not_a_directory"
    blocked_file.write_text("file blocking mkdir", encoding="utf-8")
    resolved = _http.cache_dir(preferred=blocked_file / "nested")
    assert resolved.is_dir()

    assert _http.normalise_officer_name("SMITH, Jane Mary") == "Jane Mary Smith"
    assert _http.normalise_officer_name("O'CONNOR, Sir Patrick, OBE") == "Patrick O'Connor"
    assert _http.normalise_officer_name("MCGREGOR, Dr Fiona-Anne") == "Fiona-Anne McGregor"
    assert _http.normalise_officer_name("ACME SECRETARIES LIMITED", corporate=True) == "ACME SECRETARIES LIMITED"
    assert _http.strip_party_annotations("Acme Motors Ltd (registered number 01234567)") == "Acme Motors Ltd"
    assert _http.parse_psc_ownership(["ownership-of-shares-75-to-100-percent"]) == {
        "ownership_band": "75-100%",
        "pct_min": 75.0,
        "pct_max": 100.0,
    }


def _ch_transport() -> httpx.MockTransport:
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path == "/company/05984855":
            return httpx.Response(200, json={
                "company_name": "VERTU MOTORS PLC",
                "company_number": "05984855",
                "company_status": "active",
                "type": "plc",
                "date_of_creation": "2006-11-01",
                "sic_codes": ["45111"],
                "registered_office_address": {
                    "address_line_1": "Vertu House, Fifth Avenue Business Park",
                    "locality": "Gateshead",
                    "postal_code": "NE11 0XA",
                },
                "accounts": {"overdue": False},
                "confirmation_statement": {"overdue": False},
                "has_insolvency_history": False,
            })
        if path == "/company/05984855/officers":
            return httpx.Response(200, json={"items": [
                {"name": "FORRESTER, Robert Thomas", "officer_role": "director",
                 "date_of_birth": {"month": 2, "year": 1966},
                 "links": {"officer": {"appointments": "/officers/AbC123xyz/appointments"}}},
                {"name": "FORMER, Resigned Person", "officer_role": "director", "resigned_on": "2022-05-01"},
                {"name": "SECRETARY, Company", "officer_role": "secretary"},
            ]})
        if path == "/company/05984855/persons-with-significant-control":
            return httpx.Response(200, json={"items": [
                {
                    "name": "Mr Robert Thomas Forrester",
                    "name_elements": {"forename": "Robert", "middle_name": "Thomas", "surname": "Forrester"},
                    "kind": "individual-person-with-significant-control",
                    "natures_of_control": ["ownership-of-shares-75-to-100-percent"],
                },
                {
                    "name": "Ceased Holder",
                    "ceased_on": "2021-01-01",
                    "kind": "individual-person-with-significant-control",
                    "natures_of_control": ["ownership-of-shares-25-to-50-percent"],
                },
            ]})
        if path == "/company/05984855/charges":
            return httpx.Response(200, json={
                "total_count": 3,
                "satisfied_count": 2,
                "items": [{"status": "outstanding"}, {"status": "satisfied"}, {"status": "fully-satisfied"}],
            })
        if path == "/company/05984855/insolvency":
            return httpx.Response(404, json={"errors": [{"error": "company-insolvencies-not-found"}]})
        if path == "/company/99999999":
            return httpx.Response(404, json={"errors": [{"error": "company-profile-not-found"}]})
        return httpx.Response(500, json={"error": "unexpected"})

    return httpx.MockTransport(handler)


def test_companies_house_provider_and_psc_band_comparison(monkeypatch):
    companies_house.clear_cache()
    monkeypatch.delenv("COMPANIES_HOUSE_API_KEY", raising=False)
    assert companies_house.lookup("05984855", transport=_ch_transport())["reason"] == "api_key_unconfigured"

    monkeypatch.setenv("COMPANIES_HOUSE_API_KEY", "test-free-key")
    res = companies_house.lookup("5984855", transport=_ch_transport())
    rec = res["record"]
    assert res["provider"] == "Companies House"
    assert rec["entity"]["registered_number"] == "05984855"
    assert rec["directors"] == ["Robert Thomas Forrester"]
    assert rec["officers"] == [{"name": "Robert Thomas Forrester", "role": "director", "officer_id": "AbC123xyz",
                                "dob": "1966-02"}]                      # identifiers for linking by name + DOB
    assert rec["shareholders"][0]["ownership_band"] == "75-100%"
    assert rec["charges"] == {"total": 3, "outstanding": 1, "satisfied": 2, "part_satisfied": 0}

    pol = from_dict({"version": "t", "tolerances": {"ownership_percentage_points": 0.5}})
    cmp_ok = compare_all(
        {"entity": {"name": "Vertu Motors plc", "registered_number": "05984855"},
         "directors": [{"party_id": "P-1", "name": "Robert Thomas Forrester", "dob": "1966-02"}],
         "shareholders": [{"party_id": "P-1", "name": "Robert Thomas Forrester", "pct": 80}]},
        rec,
        pol,
    )
    assert not any(d["field"] == "shareholder_pct" for d in cmp_ok["discrepancies"])
    assert cmp_ok["links"]["P-1"] == "AbC123xyz"                          # linked by name + date of birth

    cmp_bad = compare_all(
        {"entity": {"name": "Vertu Motors plc", "registered_number": "05984855"},
         "directors": [{"party_id": "P-1", "name": "Robert Thomas Forrester", "dob": "1966-02"}],
         "shareholders": [{"party_id": "P-1", "name": "Robert Thomas Forrester", "pct": 30}]},
        rec,
        pol,
    )
    assert any(d["field"] == "shareholder_pct" and d["issue"] == "outside PSC ownership band"
               for d in cmp_bad["discrepancies"])

    assert companies_house.lookup("99999999", transport=_ch_transport())["reason"] == "not_found"
    timeout_tr = httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ReadTimeout("timed out", request=req)))
    companies_house.clear_cache()
    assert companies_house.lookup("05984855", transport=timeout_tr)["reason"] == "upstream_error"


SAMPLE_UKSL_XML = b"""<?xml version="1.0" encoding="utf-8"?>
<Designations>
  <DateGenerated>01/12/2026</DateGenerated>
  <Designation>
    <UniqueID>AFG0001</UniqueID>
    <OFSIGroupID>12703</OFSIGroupID>
    <Names>
      <Name><Name6>HAJI KHAIRULLAH HAJI SATTAR MONEY EXCHANGE</Name6><NameType>Primary Name</NameType></Name>
      <Name><Name6>Haji Salam Hawala</Name6><NameType>Alias</NameType></Name>
    </Names>
    <RegimeName>The Afghanistan (Sanctions) (EU Exit) Regulations 2020</RegimeName>
    <IndividualEntityShip>Entity</IndividualEntityShip>
    <SanctionsImposed>Asset freeze</SanctionsImposed>
  </Designation>
  <Designation>
    <UniqueID>AFG0002</UniqueID>
    <OFSIGroupID>12800</OFSIGroupID>
    <Names>
      <Name><Name1>MOHAMMAD</Name1><Name2>HASSAN</Name2><Name6>AKHUND</Name6><NameType>Primary Name</NameType></Name>
    </Names>
    <RegimeName>The Afghanistan (Sanctions) (EU Exit) Regulations 2020</RegimeName>
    <IndividualEntityShip>Individual</IndividualEntityShip>
    <SanctionsImposed>Asset freeze</SanctionsImposed>
  </Designation>
</Designations>
"""


def test_uk_sanctions_streams_into_sqlite_and_reuses_cache(tmp_path):
    calls = [0]
    tr = httpx.MockTransport(lambda req: (calls.__setitem__(0, calls[0] + 1) or httpx.Response(200, content=SAMPLE_UKSL_XML)))

    r_clear = uk_sanctions.lookup("Vertu Motors plc", transport=tr, cache_folder=tmp_path, now_fn=lambda: 1000.0)
    assert r_clear["result"] == "clear" and r_clear["list_version"] == "UKSL-2026-12-01" and calls[0] == 1
    assert (tmp_path / "uk_sanctions.sqlite3").is_file() and list(tmp_path.glob("*.xml")) == []

    r_alias = uk_sanctions.lookup("Haji Salam Hawala Ltd", transport=tr, cache_folder=tmp_path, now_fn=lambda: 1100.0)
    assert calls[0] == 1 and r_alias["result"] == "potential_match" and r_alias["matches"][0]["unique_id"] == "AFG0001"

    r_ind = uk_sanctions.lookup("Akhund Mohammad Hassan", transport=tr, cache_folder=tmp_path, now_fn=lambda: 1200.0)
    assert calls[0] == 1 and r_ind["result"] == "potential_match" and r_ind["matches"][0]["unique_id"] == "AFG0002"

    fail_tr = httpx.MockTransport(lambda req: (_ for _ in ()).throw(httpx.ConnectError("offline", request=req)))
    r_stale = uk_sanctions.lookup("Vertu Motors plc", transport=fail_tr, cache_folder=tmp_path, now_fn=lambda: 1000.0 + 25 * 3600)
    assert r_stale["result"] == "clear" and r_stale["stale_cache"] is True

    r_unavail = uk_sanctions.lookup("Vertu Motors plc", transport=fail_tr, cache_folder=tmp_path / "empty", now_fn=lambda: 1000.0)
    assert r_unavail["result"] == "unavailable" and r_unavail["list_version"] == "UNAVAILABLE"


def test_adverse_media_and_credit_reference_providers(monkeypatch):
    companies_house.clear_cache()
    monkeypatch.setenv("COMPANIES_HOUSE_API_KEY", "test-free-key")
    seen_queries: list[tuple[str, str]] = []

    def media_handler(req: httpx.Request) -> httpx.Response:
        host = req.url.host
        seen_queries.append((req.url.path, str(req.url.params)))
        if "companieshouse" in host:
            return httpx.Response(200, json={"items": [{"title": "BADACTOR, John Paul", "links": {"self": "/disqualified-officers/natural/xyz"}}]})
        if "thegazette" in host:
            if req.url.path == "/company/00365335/data.json":
                return httpx.Response(200, headers={"content-type": "application/json"}, json={
                    "entry": [
                        # Benign corporate share buyback notice (2602) -> must NOT be flagged as insolvency
                        {
                            "id": "https://www.thegazette.co.uk/id/notice/4000000",
                            "f:notice-code": {"#text": "2602"},
                            "category": {"@term": "Redemption or purchase of own shares out of capital"},
                            "published": "2021-04-01T09:00:00",
                            "title": "WILKO LIMITED",
                        },
                        # Insolvency notice after shell company renamed -> MUST be caught via company number!
                        {
                            "id": "https://www.thegazette.co.uk/id/notice/5000001",
                            "f:notice-code": {"#text": "2443"},
                            "category": {"@term": "Appointment of Liquidators"},
                            "published": "2025-08-28T10:00:00",
                            "title": "WL REALISATIONS (2023) LIMITED",
                        },
                    ]
                })
            return httpx.Response(202, text="", headers={"content-type": "text/html"})
        if "news.google.com" in host:
            q_param = req.url.params.get("q") or ""
            if '"Lookers"' in q_param and '"Lookers Limited"' not in q_param:
                rss = '<?xml version="1.0"?><rss version="2.0"><channel><item><title>Former Lookers accountant jailed for dealership fraud</title><link>https://example.com/news/lookers</link><pubDate>Fri, 11 Sep 2026 10:00:00 GMT</pubDate></item></channel></rss>'
            else:
                # Headline omits middle name "Paul" -> still matches 3-token individual "John Paul Badactor"
                rss = '<?xml version="1.0"?><rss version="2.0"><channel><item><title>John Badactor convicted in dealership fraud probe</title><link>https://example.com/news/1</link><pubDate>Mon, 14 Sep 2026 09:00:00 GMT</pubDate></item></channel></rss>'
            return httpx.Response(200, text=rss, headers={"content-type": "application/xml"})
        return httpx.Response(404)

    r_hit = adverse_media.lookup("John Paul Badactor", transport=httpx.MockTransport(media_handler))
    assert r_hit["result"] == "potential_match" and len(r_hit["hits"]) == 2
    assert not any("The Gazette" in s for s in r_hit["sources_searched"])
    assert adverse_media.lookup("Vertu Motors plc", transport=httpx.MockTransport(media_handler))["result"] == "clear"

    # Company-number Gazette lookup catches renamed insolvent shell and ignores non-adverse 2602 notice
    r_co = adverse_media.lookup("Wilko Limited", registered_number="365335", transport=httpx.MockTransport(media_handler))
    assert r_co["result"] == "potential_match"
    assert "The Gazette (Company Number)" in r_co["sources_searched"]
    gaz_hits = [h for h in r_co["hits"] if "The Gazette" in h["source"]]
    assert len(gaz_hits) == 1
    assert "Appointment of Liquidators" in gaz_hits[0]["title"] and "WL REALISATIONS" in gaz_hits[0]["title"]
    assert gaz_hits[0]["url"] == "https://www.thegazette.co.uk/notice/5000001"

    # Google News RSS strips "Limited" from quoted corporate search phrase
    r_lookers = adverse_media.lookup("Lookers Limited", transport=httpx.MockTransport(media_handler))
    assert r_lookers["result"] == "potential_match"
    assert any("Lookers accountant jailed" in h["title"] for h in r_lookers["hits"])

    monkeypatch.setenv("CPA_CREDIT_REFERENCE_MODE", "public_proxy")
    proxy_tr = httpx.MockTransport(
        lambda req: httpx.Response(200, json={"entry": []}, headers={"content-type": "application/json"})
        if req.url.path == "/company/05984855/data.json" else _ch_transport().handle_request(req)
    )
    cr = credit_reference.lookup("05984855", transport=proxy_tr)
    assert cr["record"]["risk_band"] == "low_public_risk" and cr["record"]["charges_outstanding"] == 1
    assert cr["record"]["gazette_insolvency_notices"] == 0 and cr["record"]["gazette_status"] == "checked"

    adverse_proxy_tr = httpx.MockTransport(
        lambda req: httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={"entry": {"id": "https://www.thegazette.co.uk/id/notice/2948343", "f:notice-code": {"#text": "2452"}, "category": {"@term": "Winding-Up Orders"}, "title": "VERTU TEST"}},
        )
        if req.url.path == "/company/05984855/data.json" else _ch_transport().handle_request(req)
    )
    cr_adv = credit_reference.lookup("05984855", transport=adverse_proxy_tr)
    assert cr_adv["record"]["risk_band"] == "adverse_public_notice" and cr_adv["record"]["gazette_insolvency_notices"] == 1
    assert any(e["source"] == "Companies House" and "/company/05984855/charges" in e["url"]
               for e in cr_adv["record"]["evidence_items"])
    assert any("The Gazette" in e["source"] and "2948343" in e.get("url", "")
               for e in cr_adv["record"]["evidence_items"])
    assert companies_house.lookup("05984855", transport=_ch_transport())["record"]["verification_url"].endswith("/company/05984855")

    assert credit_reference.lookup("99999999", transport=proxy_tr)["record"] is None
    for mode in ("manual", "unavailable"):                     # no lookup: the credit report is uploaded
        monkeypatch.setenv("CPA_CREDIT_REFERENCE_MODE", mode)
        r = credit_reference.lookup("05984855", transport=proxy_tr)
        assert r["record"] is None and r["reason"] == "mode_manual"
    monkeypatch.setenv("CPA_CREDIT_REFERENCE_MODE", "experain")   # a typo never falls back to a lookup
    assert credit_reference.lookup("05984855", transport=proxy_tr)["reason"] == "unknown_mode:experain"


def test_not_found_records_blocking_discrepancy_and_checks_by_party_id(store, monkeypatch):
    monkeypatch.delenv("CPA_ADAPTERS_FACTORY", raising=False)
    monkeypatch.setattr(adapters, "PROVIDERS", {
        **adapters.LIVE_PROVIDERS,
        "companies_house": lambda registered_number: {"record": None, "provider": "Companies House", "reason": "not_found"},
        "sanctions": lambda party: {"result": "clear", "list_version": "UKSL-2026-12-01", "matches": [], "provider": "UK Sanctions List (FCDO/OFSI)"},
    })
    ctx = fake_ctx(session_id="nf-1", agent="entity_structure_agent")
    t.register_case("Acme Motors Ltd", "01234567", ["increased borrowing request"], "OEM partner", "Jane Smith", ctx)
    t.get_requirement_checklist(ctx)
    pid = t.record_party("A. Director", "director", ctx, source="application_form.docx")["party_id"]
    t.record_party("A. Director", "shareholder", ctx, party_id=pid, ownership_pct=100, source="application_form.docx")

    from cpa_agents.mesh.callbacks import audit_after_agent
    assert t.companies_house_lookup("01234567", ctx)["status"] == "deferred"
    assert t.compare_with_registry(ctx)["status"] == "deferred"
    audit_after_agent(ctx)
    assert ctx.state["registry_record"]["status"] == "not_found"
    disc = ctx.state["registry_discrepancies"]
    assert {"registered_number", "director", "shareholder"} <= {d["field"] for d in disc}
    assert {d["party_id"] for d in disc if d["field"] in ("director", "shareholder")} == {pid}

    # a name with a registration note is not a party ID: refused, never matched by name
    named = t.record_check_result("Acme Motors Ltd (registered number 01234567)", "sanctions", "clear",
                                  "sanctions_screen", "UKSL clear", ctx, list_version="UKSL-2026-12-01")
    assert named["status"] == "error"
    s = t.sanctions_screen("P-0", ctx)
    t.record_check_result("P-0", "sanctions", s["result"], "sanctions_screen", "UKSL clear", ctx,
                          list_version=s["list_version"])
    reg = {r["party_id"] + "/" + r["check"]: r for r in t.check_register(ctx)["register"]}
    assert reg["P-0/sanctions"]["status"] == "complete"
    assert reg["P-0/sanctions"]["list_version"] == "UKSL-2026-12-01"


def test_companies_house_paginates_beyond_100_officers_and_extracts_psc_identifiers(monkeypatch):
    companies_house.clear_cache()
    monkeypatch.setenv("COMPANIES_HOUSE_API_KEY", "test-free-key")
    page1_officers = [
        {"name": f"RESIGNED, Officer {i}", "officer_role": "director", "resigned_on": "2020-01-01"}
        for i in range(100)
    ]
    page2_officers = [
        {"name": "PAGE TWO, Active Director", "officer_role": "director",
         "date_of_birth": {"month": 9, "year": 1978}, "nationality": "British",
         "links": {"officer": {"appointments": "/officers/PG2OFF99/appointments"}}},
    ]

    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        start = int(req.url.params.get("start_index", "0"))
        if path == "/company/11223344":
            return httpx.Response(200, json={"company_name": "PAGINATED MOTORS LTD", "company_number": "11223344",
                                             "company_status": "active", "type": "ltd"})
        if path == "/company/11223344/officers":
            items = page1_officers if start == 0 else page2_officers
            return httpx.Response(200, json={"total_results": 101, "items": items})
        if path == "/company/11223344/persons-with-significant-control":
            return httpx.Response(200, json={"total_results": 1, "items": [{
                "name": "Ms Sarah Louise Connor",
                "name_elements": {"forename": "Sarah", "middle_name": "Louise", "surname": "Connor"},
                "kind": "individual-person-with-significant-control",
                "date_of_birth": {"month": 5, "year": 1982},
                "nationality": "British",
                "links": {"self": "/company/11223344/persons-with-significant-control/individual/pscAbc77"},
                "natures_of_control": ["ownership-of-shares-50-to-75-percent"],
            }]})
        return httpx.Response(404, json={})

    rec = companies_house.lookup("11223344", transport=httpx.MockTransport(handler))["record"]
    assert rec["directors"] == ["Active Director Page Two"]
    assert rec["officers"][0]["officer_id"] == "PG2OFF99" and rec["officers"][0]["dob"] == "1978-09"
    psc = rec["shareholders"][0]
    assert psc["name"] == "Sarah Louise Connor" and psc["psc_id"] == "PSC-pscAbc77"
    assert psc["dob"] == "1982-05" and psc["nationality"] == "British"


def test_uk_sanctions_v2_dobs_nationalities_entity_type_aliases_and_schema_upgrade(tmp_path):
    import sqlite3

    # Pre-seed a v1 SQLite database without schema_version == "2" to verify automatic upgrade
    v1_db = tmp_path / "uk_sanctions.sqlite3"
    conn = sqlite3.connect(str(v1_db))
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("INSERT INTO meta VALUES ('list_version', 'UKSL-OLD'), ('fetched_at', '9999999999')")
    conn.commit()
    conn.close()

    xml_v2 = b"""<?xml version="1.0" encoding="utf-8"?>
    <Designations>
      <DateGenerated>05/12/2026</DateGenerated>
      <Designation>
        <UniqueID>RUS0101</UniqueID>
        <OFSIGroupID>15001</OFSIGroupID>
        <Names>
          <Name><Name1>ROBERT</Name1><Name2>THOMAS</Name2><Name6>FORRESTER</Name6><NameType>Primary Name</NameType></Name>
        </Names>
        <IndividualDetails>
          <DOBs><DOB>15/11/1984</DOB></DOBs>
          <Nationalities><Nationality>Russian</Nationality></Nationalities>
        </IndividualDetails>
        <RegimeName>Russia (Sanctions) Regulations</RegimeName>
        <IndividualEntityShip>Individual</IndividualEntityShip>
        <SanctionsImposed>Asset freeze</SanctionsImposed>
      </Designation>
      <Designation>
        <UniqueID>RUS0202</UniqueID>
        <OFSIGroupID>15002</OFSIGroupID>
        <Names>
          <Name><Name6>JOHN SMITH TRADING</Name6><NameType>Primary Name</NameType></Name>
          <Name><Name6>John Smith</Name6><NameType>Alias</NameType></Name>
        </Names>
        <RegimeName>Russia (Sanctions) Regulations</RegimeName>
        <IndividualEntityShip>Entity</IndividualEntityShip>
        <SanctionsImposed>Asset freeze</SanctionsImposed>
      </Designation>
    </Designations>
    """
    tr = httpx.MockTransport(lambda req: httpx.Response(200, content=xml_v2))

    # 1. Namesake born 1966-02 vs designated person born 15/11/1984 -> ruled out by DOB
    r_diff_dob = adapters.screen(
        lambda party, identity=None: uk_sanctions.lookup(party, identity=identity, transport=tr, cache_folder=tmp_path, now_fn=lambda: 1000.0),
        {"party": {"name": "Robert Thomas Forrester", "aliases": ["Robbert Forester"], "dob": "1966-02", "individual": True}},
    )
    assert r_diff_dob["result"] == "clear" and r_diff_dob["matched_on"] == ["name", "dob differs"]
    assert r_diff_dob["list_version"] == "UKSL-2026-12-05"  # v1 DB was automatically rebuilt to v2

    # 2. Matching DOB (1984-11) or alias match -> potential_match retaining DOB & nationality
    r_same_dob = adapters.screen(
        lambda party, identity=None: uk_sanctions.lookup(party, identity=identity, transport=tr, cache_folder=tmp_path, now_fn=lambda: 1005.0),
        {"party": {"name": "Unlisted Official Name", "aliases": ["Robert Thomas Forrester"], "dob": "1984-11-15", "individual": True}},
    )
    assert r_same_dob["result"] == "potential_match" and r_same_dob["matched_on"] == ["name", "dob"]
    assert r_same_dob["matches"][0]["dobs"] == ["1984-11-15"]
    assert r_same_dob["matches"][0]["nationalities"] == ["Russian"]

    # 3. Individual named "John Smith" does NOT match Entity alias "John Smith"
    r_ind_vs_ent = adapters.screen(
        lambda party, identity=None: uk_sanctions.lookup(party, identity=identity, transport=tr, cache_folder=tmp_path, now_fn=lambda: 1010.0),
        {"party": {"name": "John Smith", "individual": True}},
    )
    assert r_ind_vs_ent["result"] == "clear"

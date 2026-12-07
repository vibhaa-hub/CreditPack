from cpa_agents.rules.policy import from_dict
from cpa_agents.rules.registry import compare_all, compare_people, norm_name, reconcile_ownership

POL = from_dict({"version": "t", "tolerances": {"ownership_percentage_points": 0.5}})
REG = {"entity": {"name": "ACME MOTORS LIMITED", "registered_number": "01234567", "legal_form": "Private limited company"},
       "officers": [{"name": "A. Director", "officer_id": "OF-1", "dob": "1975-06", "role": "director"},
                    {"name": "B. Second", "officer_id": "OF-2", "dob": "1980-01", "role": "director"}],
       "shareholders": [{"name": "A. Director", "officer_id": "OF-1", "dob": "1975-06", "pct": 60},
                        {"name": "Acme Holdings Ltd", "officer_id": "OF-9", "pct": 40}]}


def _party(pid, name, roles=("director",), **kw):
    return {"party_id": pid, "name": name, "roles": list(roles), **kw}


A = _party("P-1", "A. Director", ("director", "shareholder"), dob="1975-06", pct=60)
B = _party("P-2", "B. Second", dob="1980-01")
H = _party("P-3", "Acme Holdings Limited", ("shareholder",), ch_officer_id="OF-9", pct=40)


def _supplied(**over):
    base = {"entity": {"name": "Acme Motors Ltd", "registered_number": "01234567"},
            "directors": [A, B], "shareholders": [A, H]}
    base.update(over)
    return base


def test_match_after_normalising_names_and_suffixes_links_by_dob_and_officer_id():
    r = compare_all(_supplied(), REG, POL)
    assert r["matches"] and r["discrepancies"] == [] and r["ownership"]["total_pct"] == 100
    assert r["links"] == {"P-1": "OF-1", "P-2": "OF-2", "P-3": "OF-9"}
    assert norm_name("ACME MOTORS LIMITED") == norm_name("Acme Motors Ltd.")


def test_name_mismatch():
    r = compare_all(_supplied(entity={"name": "Acme Cars Ltd", "registered_number": "01234567"}), REG, POL)
    assert r["discrepancies"] == [{"field": "name", "supplied": "Acme Cars Ltd", "registry": "ACME MOTORS LIMITED",
                                   "issue": "differs"}]


def test_missing_director():
    r = compare_all(_supplied(directors=[A]), REG, POL)
    assert r["discrepancies"] == [{"field": "director", "supplied": None, "registry": "B. Second",
                                   "issue": "on registry but not supplied", "party_id": None, "officer_id": "OF-2"}]


def test_extra_shareholder():
    c = _party("P-4", "C. Investor", ("shareholder",), pct=10)
    r = compare_all(_supplied(shareholders=[{**A, "pct": 50}, H, c]), REG, POL)
    assert {"field": "shareholder", "supplied": "C. Investor", "registry": None, "issue": "supplied but not on registry",
            "party_id": "P-4", "officer_id": None} in r["discrepancies"]


def test_name_only_match_is_a_discrepancy_not_a_link():
    d, links = compare_people("director", [_party("P-1", "A. Director")], REG["officers"][:1])
    assert links == {} and d[0]["issue"].startswith("identity matched on name only")
    assert d[0]["party_id"] == "P-1" and d[0]["officer_id"] == "OF-1"


def test_two_officers_share_the_name_is_ambiguous():
    reg = [{"name": "John Smith", "officer_id": "OF-5", "dob": "1958-04"},
           {"name": "John Smith", "officer_id": "OF-6", "dob": "1989-11"}]
    d, links = compare_people("director", [_party("P-1", "John Smith")], reg)
    assert links == {} and d == [{"field": "director", "supplied": "John Smith", "registry": None,
                                  "issue": "ambiguous: 2 registry officers share this name", "party_id": "P-1",
                                  "officer_id": None, "candidates": ["OF-5", "OF-6"]}]
    d, links = compare_people("director", [_party("P-1", "John Smith", dob="1989-11")], reg)
    assert links == {"P-1": "OF-6"} and d == [{"field": "director", "supplied": None, "registry": "John Smith",
                                               "issue": "on registry but not supplied", "party_id": None,
                                               "officer_id": "OF-5"}]


def test_different_dob_is_not_a_match():
    d, links = compare_people("director", [_party("P-1", "A. Director", dob="1990-01")], REG["officers"][:1])
    assert links == {} and [x["issue"] for x in d] == ["supplied but not on registry", "on registry but not supplied"]


def test_unknown_officer_id_and_plain_string_registry_rows():
    d, _ = compare_people("director", [_party("P-1", "A. Director", ch_officer_id="OF-404")], REG["officers"][:1])
    assert d[0]["issue"] == "supplied officer ID not on registry"
    d, _ = compare_people("director", [_party("P-1", "A. Director")], ["A. Director"])
    assert d[0]["issue"].startswith("identity matched on name only")


def test_percentages_off_tolerance_and_missing():
    r = reconcile_ownership([{"name": "A", "pct": 60}, {"name": "B", "pct": 39}], POL)
    assert not r["reconciled"] and "gap 1 pts exceeds tolerance 0.5" in r["issues"][0]
    assert reconcile_ownership([{"name": "A", "pct": 60}, {"name": "B", "pct": 39.6}], POL)["reconciled"]
    assert "missing for B" in reconcile_ownership([{"name": "A", "pct": 100}, {"name": "B"}], POL)["issues"][0]


def test_no_tolerance_configured_flags_any_gap():
    r = reconcile_ownership([{"name": "A", "pct": 99.9}], from_dict({"version": "u"}))
    assert not r["reconciled"] and "NOT CONFIGURED" in r["issues"][0]

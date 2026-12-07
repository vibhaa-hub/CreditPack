"""Party identity rules (rules/parties.py): unique IDs, resolution never by name alone, merge."""
from cpa_agents.rules import parties as P

STATE = {"dealer_name": "Brightway Cars Ltd", "registered_number": "01234567"}


def _p(pid, name, **kw):
    return {"party_id": pid, "name": name, "roles": kw.pop("roles", ["director"]), "individual": True,
            "source": "form", **kw}


def test_entity_is_p0_with_company_number():
    lst = P.party_list({**STATE, "parties": [_p("P-1", "A. Director")]})
    assert lst[0]["party_id"] == "P-0" and lst[0]["company_number"] == "01234567"
    assert [p["party_id"] for p in lst] == ["P-0", "P-1"]
    assert P.find(STATE, "p-0")["name"] == "Brightway Cars Ltd"


def test_next_id_never_reuses_after_merge():
    st = {"parties": [_p("P-1", "x")], "party_seq": 3}         # P-2, P-3 existed and were merged away
    assert P.next_id(st) == ("P-4", 4)
    assert P.next_id({}) == ("P-1", 1)


def test_explicit_id_updates_and_conflicting_dob_refused():
    ps = [_p("P-1", "John Smith", dob="1958-04")]
    assert P.resolve(ps, {"party_id": "P-1", "name": "John Smith"})["action"] == "update"
    r = P.resolve(ps, {"party_id": "P-1", "name": "John Smith", "dob": "1960-02"})
    assert r["action"] == "error" and "dob: 1958-04 vs 1960-02" in r["message"]
    assert P.resolve(ps, {"party_id": "P-9", "name": "x"})["action"] == "error"


def test_officer_id_or_company_number_identifies():
    ps = [_p("P-2", "A Director", ch_officer_id="OF-1"), _p("P-3", "Holdco Ltd", company_number="999", individual=False)]
    assert P.resolve(ps, {"name": "Andrew Director", "ch_officer_id": "of-1"}) ["party_id"] == "P-2"
    assert P.resolve(ps, {"name": "Holdco Limited", "company_number": "999"})["party_id"] == "P-3"


def test_name_plus_dob_identifies_and_different_dob_is_distinct():
    ps = [_p("P-1", "John Smith", dob="1958-04")]
    assert P.resolve(ps, {"name": "john  smith", "dob": "1958-04"}) == \
        {"action": "update", "party_id": "P-1", "possible_duplicates": []}
    assert P.resolve(ps, {"name": "John Smith", "dob": "1989-11"}) == \
        {"action": "new", "party_id": None, "possible_duplicates": []}


def test_name_alone_never_merges_it_raises_possible_duplicate():
    ps = [_p("P-1", "John Smith")]
    assert P.resolve(ps, {"name": "John Smith"}) == {"action": "new", "party_id": None, "possible_duplicates": ["P-1"]}
    ps = [_p("P-1", "John Smith", dob="1958-04")]                 # one side has a DOB: still not enough
    assert P.resolve(ps, {"name": "John Smith"})["possible_duplicates"] == ["P-1"]


def test_unknown_lists_the_roster():
    r = P.unknown({**STATE, "parties": [_p("P-1", "A. Director")]}, "Brightway Cars Ltd (registered number 01234567)")
    assert r["status"] == "error" and [x["party_id"] for x in r["parties"]] == ["P-0", "P-1"]


def test_merge_moves_everything_to_the_lower_id():
    st = {**STATE, "parties": [_p("P-1", "John Smith", dob="1958-04"),
                               _p("P-2", "John Smith", roles=["shareholder"], pct=60, nationality="British")],
          "checks": [{"party_id": "P-2", "check": "kyc", "result": "clear"}, {"party_id": "P-1", "check": "aml"}],
          "hits_open": [{"party_id": "P-2", "check": "sanctions"}],
          "exceptions": [{"rule": "R2", "item": "P-2/kyc"}, {"rule": "R2", "item": "P-12/kyc"}]}
    delta, err = P.merge(st, "P-2", "P-1")
    assert err is None
    assert [p["party_id"] for p in delta["parties"]] == ["P-1"]
    kept = delta["parties"][0]
    assert kept["roles"] == ["director", "shareholder"] and kept["pct"] == 60 and kept["nationality"] == "British"
    assert kept["merged_from"] == ["P-2"]
    assert {c["party_id"] for c in delta["checks"]} == {"P-1"}
    assert delta["hits_open"][0]["party_id"] == "P-1"
    assert [e["item"] for e in delta["exceptions"]] == ["P-1/kyc", "P-12/kyc"]


def test_merge_refuses_conflicts_entity_and_self():
    st = {**STATE, "parties": [_p("P-1", "John Smith", dob="1958-04"), _p("P-2", "John Smith", dob="1989-11")]}
    assert "dob" in P.merge(st, "P-1", "P-2")[1]
    assert "P-0" in P.merge(st, "P-0", "P-1")[1]
    assert P.merge(st, "P-1", "P-1")[1] == "cannot merge a party with itself"
    assert "unknown" in P.merge(st, "P-1", "P-7")[1]

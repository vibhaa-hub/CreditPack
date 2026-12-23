from workbench.human_tasks import human_tasks, queue_tasks

CRA = dict(check="cra", item="relationship/cra", status="outstanding")
GATE = dict(check_register=[CRA], submission_may_be_authorised=False)


def test_shared_cra_reopens_and_is_never_counted_twice():
    st = {"gate_status": "BLOCKED", "submission_authorised_by": "Old approval"}
    for status in ("outstanding", "reperform"):
        tasks = human_tasks(st, dict(GATE, check_register=[dict(CRA, status=status)]), [])
        assert [t["status"] for t in tasks] == ["pending", "blocked"]
        assert tasks[0]["roles"] == ["Onboarding Analyst", "Financial Crime Analyst"]
        for roles in (["onboarding_analyst"], ["financial_crime_analyst"],
                      ["onboarding_analyst", "financial_crime_analyst"]):
            assert len(queue_tasks(st, tasks, {"roles": roles})) == 1
        assert not queue_tasks(st, tasks, {"roles": ["operations"]})


def test_reused_excepted_and_inapplicable():
    for extra, expected in [
        (dict(check_register=[dict(CRA, status="complete", reused=True)]), "reused"),
        (dict(advisories=[{"exception": {"rule": "R2", "item": CRA["item"]}}]), "excepted"),
        (dict(check_register=[dict(CRA, status="complete")]), "complete"),
    ]:
        tasks = human_tasks({}, dict(GATE, **extra, submission_may_be_authorised=True), [])
        assert [t["status"] for t in tasks] == [expected, "pending"]
        assert tasks[-1]["action"] == "authorise_submission"
    assert not any(t["group"] == "risk" for t in human_tasks({}, dict(GATE, check_register=[]), []))


def test_no_double_counted_hit_or_extra_roles():
    row = dict(check="adverse_media", party_id="P-1", party="A", status="hold", item="P-1/adverse_media")
    st = {"hits_open": [row]}
    tasks = human_tasks(st, dict(GATE, check_register=[row]), [])
    assert len(tasks) == 2
    assert tasks[0]["roles"] == ["Financial Crime Analyst"]
    assert not queue_tasks(st, tasks, {"roles": ["onboarding_analyst"]})


def test_owner_preparer_and_credit_restrictions():
    st = {"owner": "Jane", "lending_request": {"preparer": "June"}}
    tasks = human_tasks(st, None, [])
    assert not queue_tasks(st, tasks, {"roles": ["pricing_authority"], "display_name": "June"})
    assert len(queue_tasks(st, tasks, {"roles": ["pricing_authority"], "display_name": "Jim"})) == 1
    # DT-1 permits owner confirmation only without a current proposal.
    st.pop("lending_request")
    st["applicability"] = {"activities": {"request": {"decision": "CONFIRM"}}}
    tasks = human_tasks(st, None, [])
    owner = {"roles": ["wholesale_manager"], "display_name": "Jane"}
    assert len(queue_tasks(st, tasks, owner)) == 1
    assert not queue_tasks(st, tasks, dict(owner, display_name="June"))
    assert not queue_tasks(st, tasks, dict(owner, roles=["credit_underwriter", "account_manager"]))


def test_only_six_groups_and_submitted_cases_do_not_reopen():
    st = {"sections": {"background": {"reviewed": False, "text": "text"}}, "lending_request": {},
          "registry_discrepancies": [{"field": "name"}], "possible_duplicates": [{"name": "A"}]}
    gate = dict(GATE, gaps=[{"rule": "R1", "requirement": "lending_request"},
                            {"rule": "R1", "requirement": "credit_reference"}])
    recon = [{"severity": "BLOCK", "review": {"title": "Review accounts"}}]
    tasks = human_tasks(st, gate, recon)
    assert {t["group"] for t in tasks} == {"risk", "documents", "financial", "pack", "pricing", "submission"}
    assert len(queue_tasks(st, tasks, {"roles": ["onboarding_analyst"]})) == 3
    st["submitted"] = {"pack_version": 1}
    assert all(t["status"] == "complete" for t in human_tasks(st, gate, recon))


def test_pricing_waits_for_screening_without_assigning_confirmation():
    state = {"hits_open": [{"party_id": "P-1", "party_name": "Sam", "check": "sanctions"}],
             "applicability": {"activities": {"request": {"decision": "PERFORM", "reason": "paused: open screening hit"}}}}
    gate = {"submission_may_be_authorised": False, "gaps": [{"rule": "R1", "requirement": "lending_request"}]}
    tasks = human_tasks(state, gate, [])
    pricing = next(t for t in tasks if t["group"] == "pricing")
    assert pricing["blocked_by"] == ["Financial Crime Analyst"] and pricing["tab"] == "checks"
    assert pricing["action"] is None and not pricing["roles"]
    assert len(queue_tasks(state, tasks)) == 1
    assert not queue_tasks(state, tasks, {"roles": ["account_manager", "pricing_authority"]})


def test_confirmation_and_approval_are_distinct_and_show_actual_performer():
    st = {"owner": "Jane", "applicability": {"activities": {"request": {"decision": "CONFIRM"}}}}
    task, = human_tasks(st, None, [])
    assert (task["action"], task["roles"]) == ("confirm_terms", ["Case Owner"])
    st["lending_request"] = {"preparer": "Jane"}
    task, = human_tasks(st, None, [])
    assert (task["action"], task["roles"]) == ("authorise_pricing", ["Pricing Authority"])
    assert not queue_tasks(st, [task], {"display_name": "Jane", "roles": ["account_manager", "pricing_authority"]})
    st["pricing_authorised_by"] = "Mary (pc2, pricing_authority)"
    task, = human_tasks(st, None, [])
    assert task["by"] == st["pricing_authorised_by"] and task["status"] == "complete"
    assert not queue_tasks(st, [task])


def test_name_hold_routes_to_onboarding_instead_of_manual_screening():
    row = dict(check="sanctions", party_id="P", party="Sam", status="open", item="P/sanctions", name_resolved=False)
    task = human_tasks({}, dict(GATE, check_register=[row]), [])[0]
    assert task["blocked_by"] == ["Onboarding Analyst"]
    assert task["tab"] == "evidence" and task["status"] == "blocked"

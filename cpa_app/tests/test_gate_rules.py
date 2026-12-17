import copy

from cpa_agents.rules.gate import evaluate
from cpa_agents.rules.policy import from_dict

FULL_POLICY = from_dict({"version": "full-1", "fca_regulatory_scope": "SME-defined", "credit_reference_required": True,
                         "validity_days": {"financial_statements": 450, "registry_result": 90,
                                           "sanctions_screening": 90, "idv_result": 365, "adverse_media": 90,
                                           "credit_reference_result": 90}})
AS_AT = "2026-11-14"
SEC = lambda text: {"text": text, "evidence": ["FY2025 accounts"], "reviewed": True, "label": "non-human draft"}

READY = {
    "dealer_name": "Acme Motors Ltd",
    "checklist": {"entity": "R", "parties": "R", "checks": "R", "cra": "R", "media": "R",
                  "financial": "R", "security": "R", "request": "R"},
    "parties": [{"party_id": "P-1", "name": "A. Director", "roles": ["director"], "individual": True}],
    "info_items": [{"info_class": c, "as_at": "2026-11-03"} for c in
                   ("entity", "director", "shareholder", "financial", "security", "consent", "data_protection")],
    "checks": [{"party_id": p, "check": c, "result": "clear", "date": "2026-11-10"}
               for p in ("P-0", "P-1") for c in ("kyc", "aml", "sanctions", "adverse_media")]
              + [{"party_id": "P-1", "check": "idv", "result": "clear", "date": "2026-11-10"}],
    "cra_recorded_by": "analyst-7",
    "sections": {"business_background": SEC("Acme is a franchise dealer."),
                 "management_assessment": SEC("Management is experienced."),
                 "conduct_performance": SEC("Gearing is 1.50x and utilisation 80.00%."),
                 "security_review": SEC("Debenture held."),
                 "esg": SEC("No ESG concerns recorded.")},
    "measures": {"gearing_x": 1.5, "utilisation_pct": 80.0},
    "lending_request": {"facility_type": "wholesale", "amount": 5_500_000, "preparer": "Jane Smith"},
    "pricing_authorised_by": "pricing-committee-2",
    "registry_record": {"retrieved": "2026-11-10"},
    "credit_reference": {"provider": "Experian (STUB)", "score_band": "B", "as_at": "2026-11-01", "retrieved": "2026-11-10"},
}


def _eval(**changes):
    st = copy.deepcopy(READY)
    for k, v in changes.items():
        if v is None:
            st.pop(k, None)
        else:
            st[k] = v
    return evaluate(st, FULL_POLICY, AS_AT)


def _rules(r):
    return {g["rule"] for g in r["gaps"]}


def test_full_case_passes_r8():
    r = _eval()
    assert r["result"] == "PASS" and r["deciding_rule"] == "R8" and r["gaps"] == []
    assert r["completeness"]["display"] == "100.00%" and r["submission_may_be_authorised"]
    assert r["policy_version"] == "full-1"


def test_r1_missing_information_section_request_pricing():
    st = copy.deepcopy(READY["info_items"])[:-1]           # drop data_protection
    r = _eval(info_items=st, lending_request=None)
    assert r["result"] == "BLOCK" and r["deciding_rule"] == "R1"
    reasons = " | ".join(g["reason"] for g in r["gaps"])
    assert "Data protection" in reasons and "lending request missing" in reasons
    assert all(g["action"] for g in r["gaps"])              # BR-U04: every block has a corrective action
    secs = {k: v for k, v in READY["sections"].items() if k != "security_review"}
    assert "security_review" in " ".join(g["reason"] for g in _eval(sections=secs)["gaps"])


def test_r1_preparer_cannot_authorise_pricing():
    assert "BR-E02" in _eval(pricing_authorised_by="Jane Smith")["gaps"][0]["reason"]


def test_r2_outstanding_check_and_cra():
    r = _eval(checks=READY["checks"][1:], cra_recorded_by=None)
    assert r["deciding_rule"] == "R2" and {"R2"} == _rules(r)
    assert any("P-0/kyc" == g.get("item") and "Acme Motors Ltd (P-0)" in g["reason"] for g in r["gaps"])
    assert any("CRA" in g["reason"] for g in r["gaps"])


def test_r2_party_added_late_must_be_screened():
    parties = READY["parties"] + [{"party_id": "P-2", "name": "New Shareholder Ltd", "roles": ["shareholder"]}]
    r = _eval(parties=parties)
    assert any(g.get("item") == "P-2/sanctions" for g in r["gaps"])


def test_r2_authorised_exception_releases_item():
    exc = [{"rule": "R2", "item": "P-0/kyc", "approved_by": "head-of-onboarding", "reason": "group KYC on file"}]
    r = _eval(checks=READY["checks"][1:], exceptions=exc)
    assert r["result"] == "ADVISORY" and any("exception" in a["reason"] for a in r["advisories"])


def test_r3_undispositioned_hit_and_halt():
    r = _eval(hits_open=[{"party_id": "P-1", "party_name": "A. Director", "check": "sanctions",
                          "result": "potential_match"}])
    assert "R3" in _rules(r)
    assert "A. Director (P-1)" in r["gaps"][0]["reason"] and "UK Sanctions" in r["gaps"][0]["reason"]
    assert any("halted" in g["reason"].lower() for g in _eval(case_halted=True)["gaps"])
    confirmed = _eval(hits_open=[{"party_id": "P-1", "party_name": "A. Director", "check": "sanctions",
                                  "result": "confirmed_match"}])
    assert any("halted" in g["reason"].lower() and "A. Director (P-1)" in g["reason"] for g in confirmed["gaps"])      # derived from the open hit


def test_r1_registry_discrepancy_names_party_and_onboarding_analyst():
    r = _eval(registry_discrepancies=[{
        "field": "director",
        "supplied": "Robbert Forester",
        "registry": "Robert Thomas Forrester",
        "party_id": "P-1",
        "issue": "potential name match on registry",
    }])
    gap = next(g for g in r["gaps"] if "Registry discrepancy" in g["reason"])
    assert "Robbert Forester" in gap["reason"]
    assert "Robert Thomas Forrester" in gap["reason"]
    assert "P-1" in gap["reason"]
    assert "Onboarding Analyst" in gap["action"]


def test_r4_unreviewed_decision_language_uncited():
    secs = copy.deepcopy(READY["sections"])
    secs["business_background"]["reviewed"] = False
    secs["management_assessment"]["text"] = "We recommend approval."
    secs["security_review"]["evidence"] = []
    reasons = [g["reason"] for g in _eval(sections=secs)["gaps"]]
    assert any("not accepted" in x for x in reasons) and any("BR-D12" in x for x in reasons)
    assert any("ARCH-G08" in x for x in reasons) and _eval(sections=secs)["deciding_rule"] == "R4"


def test_r5_numbers_inconsistent():
    secs = copy.deepcopy(READY["sections"])
    secs["conduct_performance"]["text"] = "Gearing is 1.65x. The facility increase to 6,000,000 is requested."
    r = _eval(sections=secs)
    assert r["deciding_rule"] == "R5" and len([g for g in r["gaps"] if g["rule"] == "R5"]) == 2


LIVE_MISTRAL_SENTENCES = [   # accurate sentences that the first R5 version wrongly blocked (live run 2026-11-14)
    "Legal entity: ACME MOTORS LIMITED, registered number 01234567, a private limited company.",
    "increase of the wholesale facility limit from GBP 4,500,000 to GBP 5,500,000, +GBP 1,000,000",
    "Security cover (calculated): 1.20x - security value GBP 6,600,000 against the requested facility limit of GBP 5,500,000.",
    "wholesale facility drawn GBP 3,600,000 against current limit GBP 4,500,000 (80.00% utilised; headroom 900,000)",
    "Borrowing profile: wholesale - drawn 3,600,000, limit 4,500,000, utilisation 80.00%.",
    "- Current ratio: current assets 6,200,000 / current liabilities 4,000,000 → 1.55 (CALC-002)",
    "- Gearing: total borrowings 4,500,000 / net worth 3,000,000 → 1.50x (CALC-001)",
]


def test_r5_accepts_every_evidenced_amount_from_live_run():
    secs = copy.deepcopy(READY["sections"])
    secs["conduct_performance"]["text"] = " ".join(LIVE_MISTRAL_SENTENCES)
    lr = {**READY["lending_request"], "current_limit": 4_500_000}
    r = _eval(sections=secs, lending_request=lr, security={"value": 6_600_000},
              facilities=[{"lending_line": "wholesale", "drawn": 3_600_000, "limit": 4_500_000}],
              financial_statements=[{"figures": {"current_assets": 6_200_000, "current_liabilities": 4_000_000,
                                                 "total_borrowings": 4_500_000, "net_worth": 3_000_000}}])
    assert [g for g in r["gaps"] if g["rule"] == "R5"] == [] and r["result"] == "PASS"


def test_r5_still_flags_a_wrong_ratio_after_its_inputs():
    secs = copy.deepcopy(READY["sections"])
    secs["conduct_performance"]["text"] = "- Current ratio: current assets 6,200,000 / current liabilities 4,000,000 -> 1.65"
    r = _eval(sections=secs, measures={"current_ratio": 1.55},
              financial_statements=[{"figures": {"current_assets": 6_200_000, "current_liabilities": 4_000_000}}])
    assert [g["reason"] for g in r["gaps"]] == ["conduct_performance states current_ratio 1.65, analysis shows 1.55"]


def test_r5_flags_amount_matching_no_case_figure():
    secs = copy.deepcopy(READY["sections"])
    secs["conduct_performance"]["text"] = "Turnover of GBP 15,000,000 supports a limit of £7,250,000."
    st = {"financial_statements": [{"figures": {"turnover": 15_000_000}}]}
    r = _eval(sections=secs, **st)
    assert [g["reason"].split(",")[0] for g in r["gaps"] if g["rule"] == "R5"] == ["conduct_performance states amount 7"]


def test_r6_stale_information_and_exception():
    items = copy.deepcopy(READY["info_items"])
    items[3]["as_at"] = "2024-12-31"                      # financial statements > 450 days old
    r = _eval(info_items=items)
    assert r["deciding_rule"] == "R6" and "Request updated statements" in r["gaps"][0]["action"]
    exc = [{"rule": "R6", "item": "financial dated 2024-12-31", "approved_by": "credit-manager", "reason": "FY26 due"}]
    assert _eval(info_items=items, exceptions=exc)["result"] == "ADVISORY"
    no_approver = [{**exc[0], "approved_by": None}]
    assert _eval(info_items=items, exceptions=no_approver)["result"] == "BLOCK"   # BR-E04


def test_r7_advisory_only_may_proceed():
    secs = {k: v for k, v in READY["sections"].items() if k != "esg"}
    r = _eval(sections=secs)
    assert r["result"] == "ADVISORY" and r["submission_may_be_authorised"] and r["gaps"] == []


def test_first_block_rule_wins_and_all_gaps_listed():
    r = _eval(lending_request=None, hits_open=[{"party_id": "P-1", "check": "kyc"}])
    assert r["deciding_rule"] == "R1" and {"R1", "R3"} <= _rules(r)


def test_unset_policy_reports_configuration_gaps_as_advisories():
    r = evaluate(copy.deepcopy(READY), from_dict({"version": "unset"}), AS_AT)
    assert r["result"] == "ADVISORY"
    assert any("NOT CONFIGURED" in a["reason"] for a in r["advisories"])


def test_unresolved_registry_discrepancy_blocks():
    d = [{"field": "director", "issue": "on registry but not supplied"}]
    assert "BR-D01" in _eval(registry_discrepancies=d)["gaps"][0]["action"]
    assert _eval(registry_discrepancies=[{**d[0], "resolved_by": "Jane Smith"}])["result"] == "PASS"


def test_r1_missing_credit_reference_blocks_when_policy_requires_it():
    r = _eval(credit_reference=None)
    assert r["deciding_rule"] == "R1"
    assert any(g["reason"] == "credit reference result missing" and "REQ-012" in g["action"] for g in r["gaps"])
    assert r["mandatory_items"]["complete"] < r["mandatory_items"]["applicable"]


def test_missing_credit_reference_is_advisory_or_ignored_per_policy():
    data = copy.deepcopy(FULL_POLICY.data)
    data.pop("credit_reference_required")                 # NOT CONFIGURED -> advisory, never a guess
    st = copy.deepcopy(READY); st.pop("credit_reference")
    r = evaluate(st, from_dict(data), AS_AT)
    assert r["result"] == "ADVISORY" and any("credit_reference_required" in a["action"] for a in r["advisories"])
    data["credit_reference_required"] = False             # explicitly not required -> nothing reported
    r = evaluate(st, from_dict(data), AS_AT)
    assert r["result"] == "PASS" and not any("credit reference" in a["reason"] for a in r["advisories"])


def test_r6_stale_credit_reference_and_exception():
    old = {**READY["credit_reference"], "as_at": "2026-06-01"}   # 166 days before AS_AT, validity 90
    r = _eval(credit_reference=old)
    assert r["deciding_rule"] == "R6"
    gap = next(g for g in r["gaps"] if g["rule"] == "R6")
    assert gap["item"] == "credit reference result dated 2026-06-01" and "refresh" in gap["action"]
    exc = [{"rule": "R6", "item": gap["item"], "approved_by": "credit-manager", "reason": "refresh ordered"}]
    assert _eval(credit_reference=old, exceptions=exc)["result"] == "ADVISORY"


def test_credit_reference_age_uses_bureau_date_not_fetch_date():
    fresh_fetch = {**READY["credit_reference"], "as_at": "2026-06-01", "retrieved": "2026-11-13"}
    assert _eval(credit_reference=fresh_fetch)["deciding_rule"] == "R6"
    undated = {"provider": "Experian (STUB)", "score_band": "B"}
    assert _eval(credit_reference=undated)["deciding_rule"] == "R6"     # undated counts as stale


def test_credit_reference_validity_unset_is_advisory():
    data = copy.deepcopy(FULL_POLICY.data); data["validity_days"].pop("credit_reference_result")
    r = evaluate(copy.deepcopy(READY), from_dict(data), AS_AT)
    assert r["result"] == "ADVISORY"
    assert any(a["reason"].startswith("cannot confirm credit reference result dated 2026-11-01") for a in r["advisories"])


def test_r1_unresolved_possible_duplicate_blocks_until_owner_resolves():
    smith = lambda pid: {"party_id": pid, "name": "John Smith", "roles": ["director"], "individual": True}
    parties = READY["parties"] + [smith("P-2"), smith("P-3")]
    checks = READY["checks"] + [{"party_id": p, "check": c, "result": "clear", "date": "2026-11-10"}
                                for p in ("P-2", "P-3") for c in ("kyc", "aml", "sanctions", "adverse_media", "idv")]
    dup = {"id": "D-1", "party_ids": ["P-2", "P-3"], "name": "John Smith", "resolved_by": None}
    r = _eval(parties=parties, checks=checks, possible_duplicates=[dup])
    assert r["deciding_rule"] == "R1"
    g = next(g for g in r["gaps"] if g.get("item") == "D-1")
    assert g["reason"] == "possible duplicate party: P-2 and P-3 share the name John Smith" and "merge" in g["action"]
    resolved = {**dup, "resolved_by": "Jane Smith", "outcome": "distinct", "reason": "different DOBs on passports"}
    assert _eval(parties=parties, checks=checks, possible_duplicates=[resolved])["result"] == "PASS"


def test_exception_is_per_party_id_not_per_name():
    smith = lambda pid: {"party_id": pid, "name": "John Smith", "roles": ["director"], "individual": True}
    parties = READY["parties"] + [smith("P-2"), smith("P-3")]
    checks = READY["checks"] + [{"party_id": p, "check": c, "result": "clear", "date": "2026-11-10"}
                                for p in ("P-2", "P-3") for c in ("aml", "sanctions", "adverse_media", "idv")]
    exc = [{"rule": "R2", "item": "P-2/kyc", "approved_by": "head-of-onboarding", "reason": "group KYC"}]
    r = _eval(parties=parties, checks=checks, exceptions=exc)
    assert [g["item"] for g in r["gaps"] if g["rule"] == "R2"] == ["P-3/kyc"]
    assert any(a["rule"] == "R2" and "P-2/kyc" in a["reason"] for a in r["advisories"])


def test_iso_date_near_measure_label_is_not_mistaken_for_figure():
    secs = copy.deepcopy(READY["sections"])
    secs["conduct_performance"] = SEC("Facility utilisation as at 2026-11-01 is 80.00%, with gearing 1.50x.")
    r = _eval(sections=secs)
    assert r["result"] == "PASS" and r["gaps"] == []


# ---------- registry unavailable: manual verification (REQ-092) ----------
UNAVAILABLE = {"status": "unavailable", "retrieved": "2026-11-10", "provider": "Companies House"}
VERIFIED = {"basis": "manual_verification", "source": "Companies House web service", "as_at": "2026-11-12",
            "outcome": "matches supplied details", "details": "name, number, directors checked",
            "recorded_by": "Onboarding Four (Onboarding Analyst)"}


def test_unavailable_registry_blocks_until_verified():
    r = _eval(registry_record=UNAVAILABLE)
    g = [x for x in r["gaps"] if "registry verification outstanding" in x["reason"]]
    assert r["result"] == "BLOCK" and g and "Onboarding Analyst" in g[0]["action"]
    r = _eval(registry_record=UNAVAILABLE, registry_verification=VERIFIED)
    assert not any("registry" in x["reason"] for x in r["gaps"]) and r["result"] in ("PASS", "ADVISORY")


def test_manual_differences_block_unless_excepted():
    diff = {**VERIFIED, "outcome": "differences found", "details": "director B missing"}
    r = _eval(registry_record=UNAVAILABLE, registry_verification=diff)
    assert any("registry differences recorded" in x["reason"] and "director B missing" in x["reason"] for x in r["gaps"])
    exc = [{"rule": "R1", "item": "registry/manual_verification", "approved_by": "fc7", "reason": "dealer explained"}]
    r = _eval(registry_record=UNAVAILABLE, registry_verification=diff, exceptions=exc)
    assert not any("registry differences" in x["reason"] for x in r["gaps"])
    assert any("under authorised exception" in a["reason"] for a in r["advisories"])


def test_live_record_ignores_manual_verification():
    diff = {**VERIFIED, "outcome": "differences found"}
    r = _eval(registry_verification=diff)              # READY holds a live registry record
    assert not any("registry" in x["reason"] for x in r["gaps"])


def test_old_manual_verification_is_stale():
    old = {**VERIFIED, "as_at": "2026-07-01"}           # 136 days before AS_AT, registry validity 90
    r = _eval(registry_record=UNAVAILABLE, registry_verification=old)
    assert any(x["rule"] == "R6" and "registry record past validity" in x["reason"] for x in r["gaps"])

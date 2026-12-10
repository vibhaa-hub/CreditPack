"""Due diligence check rules: mandatory register (REQ-025..031 from DT-1 × parties), DT-3 outcome
to action and case effect, re-performance on expiry (BR-P11) and manual alternatives (REQ-035/092).
Hits are never cleared here: only a recorded human disposition clears a hit (REQ-032, BR-P03)."""
from .parties import party_list
from .policy import Policy
from .validity import assess


CHECK_TYPES = ("kyc", "aml", "sanctions", "idv", "adverse_media", "fca_regulatory")
CHECK_VALIDITY_CLASS = {"sanctions": "sanctions_screening", "idv": "idv_result", "adverse_media": "adverse_media"}

# DT-3: outcome -> (required action, case effect, state effect)
DT3 = {
    "clear": ("Record result, source, list or data version and date", "Check complete", "complete"),
    "potential_match": ("Present to authorised person for disposition; record rationale",
                        "Hold - submission blocked until dispositioned", "hit_open"),
    "confirmed_match": ("Escalate per policy (OQ-02); apply any restriction on onward disclosure required by "
                        "law - verify with counsel", "Hold - case halted pending Financial Crime Compliance", "halted"),
    "unavailable": ("Use manual alternative with evidence (REQ-092) or hold", "Check open until evidenced", "open"),
    "expired": ("Re-perform (BR-P11)", "Check open", "open"),
    "idv_failed": ("Record failure; notify case owner; request alternative evidence", "Check open", "open"),
}
ALIASES = {"adverse_finding": "potential_match", "failed": "idv_failed", "match": "potential_match"}


def normalise_outcome(result: str) -> str:
    r = (result or "").strip().lower().replace(" ", "_")
    r = ALIASES.get(r, r)
    if r not in DT3:
        raise ValueError(f"unknown check outcome {result!r}; use one of {sorted(DT3)}")
    return r


def outcome(result: str) -> dict:
    """DT-3 row for a check outcome."""
    r = normalise_outcome(result)
    action, effect, state_effect = DT3[r]
    return {"outcome": r, "action": action, "case_effect": effect, "state_effect": state_effect,
            "opens_hit": state_effect in ("hit_open", "halted"), "halts_case": state_effect == "halted"}


def halted(state: dict) -> bool:
    """The case is halted (DT-3) while an open hit has a halting outcome (confirmed_match), or after an
    analyst recorded a true match (`case_halted`, set only by that human decision). Derived rather than
    stored by agents, so the parallel due-diligence agents never write a shared flag."""
    if state.get("case_halted"):
        return True
    for h in state.get("hits_open") or []:
        try:
            if outcome(h.get("result") or "")["halts_case"]:
                return True
        except ValueError:
            continue
    return False


def parties_from_state(state: dict) -> list[dict]:
    """Entity (P-0) plus every recorded director, shareholder and UBO, one entry per party ID
    (BR-D02: all are screened). Two parties with the same name are two entries."""
    return [{"party_id": p["party_id"], "name": p["name"], "role": ", ".join(p.get("roles") or []),
             "individual": bool(p.get("individual"))} for p in party_list(state)]


def mandatory_register(checklist: dict, parties: list[dict]) -> list[dict]:
    """Which check each party needs, from the DT-1 markers. 'R' = required; 'C' = conditional
    (delta only: required for new or changed parties, or when the earlier result expired).
    Lines are keyed by party ID; `party` is the display name only."""
    out = []
    checks_marker, media_marker = checklist.get("checks"), checklist.get("media")

    def line(p, chk, marker):
        return {"party_id": p["party_id"], "party": p["name"], "role": p["role"], "check": chk, "marker": marker,
                "item": f"{p['party_id']}/{chk}"}
    for p in parties:
        if checks_marker in ("R", "C"):
            for chk in ("kyc", "aml", "sanctions") + (("idv",) if p["individual"] else ()):
                out.append(line(p, chk, checks_marker))
        if media_marker in ("R", "C"):
            out.append(line(p, "adverse_media", media_marker))
    if checklist.get("cra") in ("R", "C"):
        out.append({"party_id": "relationship", "party": "relationship", "role": "relationship", "check": "cra",
                    "marker": checklist["cra"], "item": "relationship/cra"})
    return out


def validate_manual(record: dict) -> list[str]:
    """REQ-035/092: a manual check or manual alternative needs performer, evidence and source."""
    missing = [f for f in ("performed_by", "evidence_ref", "tool_used") if not record.get(f)]
    return [f"manual check missing {m}" for m in missing]


def latest(records: list[dict], party_id: str, check: str) -> dict | None:
    """The most recent result for one party ID and check. Records are never matched by name."""
    hits = [r for r in records if r.get("party_id") == party_id and r.get("check") == check]
    return hits[-1] if hits else None


def register_status(register: list[dict], records: list[dict], hits_open: list[dict], as_at: str,
                    policy: Policy, cra_recorded: bool) -> list[dict]:
    """Status of every register line: complete / outstanding / open / hold / halted / reperform."""
    status = []
    open_keys = {(h.get("party_id"), h.get("check")) for h in hits_open or []}
    for line in register:
        st = dict(line)
        if line["check"] == "cra":
            st.update(status="complete" if cra_recorded else "outstanding",
                      reason=None if cra_recorded else "CRA outcome not recorded by the assessor (BR-D03)")
            status.append(st)
            continue
        rec = latest(records, line["party_id"], line["check"])
        if rec is None:
            st.update(status="outstanding",
                      reason=f"{line['check']} not performed for {line['party']} ({line['party_id']})")
        else:
            o = outcome(rec["result"])
            if (line["party_id"], line["check"]) in open_keys:
                st.update(status="halted" if o["halts_case"] else "hold", reason=o["case_effect"])
            elif o["state_effect"] == "complete" or (rec.get("manual") and not validate_manual(rec)
                                                    and o["outcome"] == "unavailable"):
                vc = CHECK_VALIDITY_CLASS.get(line["check"])
                v = assess(vc, rec.get("date"), as_at, policy) if vc else None
                if v and v["stale"]:
                    st.update(status="reperform", reason=f"{line['check']} expired: {v['action']} (BR-P11)")
                else:
                    st.update(status="complete", reason=None, manual=bool(rec.get("manual")))
            elif o["outcome"] in ("potential_match", "confirmed_match"):
                st.update(status="complete", reason=None, dispositioned=True)   # hit no longer open
            else:
                st.update(status="open", reason=o["case_effect"] + f" ({o['action']})")
            st.update(tool_used=rec.get("tool_used"), list_version=rec.get("list_version"),
                      evidence_ref=rec.get("evidence_ref"), check_date=rec.get("date"))
            if rec.get("evidence_items"):
                st["evidence_items"] = rec["evidence_items"]
            if rec.get("sources_searched"):
                st["sources_searched"] = rec["sources_searched"]
        status.append(st)
    return status

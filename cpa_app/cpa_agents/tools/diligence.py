"""Due Diligence & Screening tools (P-04; REQ-025..037, DT-3, BR-P02/P03/P11, BR-D02).
No tool here can clear a hit: hits leave `hits_open` only through a recorded human decision."""
from google.adk.tools import ToolContext

from ..rules import checks as ch
from ..rules import parties as P
from ..ldu.services import adapters
from ._common import S, append, collect, need_case, policy, today

RECORDABLE = ("kyc", "aml", "sanctions", "idv", "adverse_media", "fca_regulatory")


def _party(st, party_id):
    p = P.find(st, party_id)
    return (p, None) if p else (None, P.unknown(st, party_id))


def _identity(p: dict) -> dict:
    return {"name": p["name"], "dob": p.get("dob"), "nationality": p.get("nationality"),
            "individual": bool(p.get("individual")), "company_number": p.get("company_number")}


def sanctions_screen(party_id: str, tool_context: ToolContext) -> dict:
    """Screen one party, by party_id (from check_register; P-0 is the dealer entity), against
    sanctions lists (STUB data until the screening adapter exists). The provider receives the party's
    name with its date of birth, nationality and type, so a namesake is not mistaken for a listed
    person. Then record the result with record_check_result."""
    st = S(tool_context)
    p, err = _party(st, party_id)
    if err:
        return err
    r = adapters.lookup("sanctions", party=_identity(p))              # external-adapters LDU
    return {"status": "ok", "party_id": p["party_id"], "party_name": p["name"], "result": r["result"],
            "matched_on": r.get("matched_on", []), "identifiers_sent": r.get("identifiers_sent", []),
            "list_version": r.get("list_version", "STUB"), "date": today()}


def adverse_media_search(party_id: str, tool_context: ToolContext) -> dict:
    """Adverse media search for one party, by party_id (STUB data until the adapter exists). Anything
    adverse is a potential_match for human disposition."""
    st = S(tool_context)
    p, err = _party(st, party_id)
    if err:
        return err
    r = adapters.lookup("adverse_media", party=_identity(p))          # external-adapters LDU
    return {"status": "ok", "party_id": p["party_id"], "party_name": p["name"], "result": r["result"],
            "matched_on": r.get("matched_on", []), "identifiers_sent": r.get("identifiers_sent", []),
            "sources_searched": r.get("sources_searched", ["STUB news index"]), "date": today()}


def record_check_result(party_id: str, check: str, result: str, tool_used: str, evidence_ref: str,
                        tool_context: ToolContext, manual: bool = False, performed_by: str = "",
                        scope: str = "", check_date: str = "") -> dict:
    """Record one check for one party, by party_id exactly as check_register lists it (REQ-033);
    a name is refused. check: kyc | aml | sanctions | idv | adverse_media | fca_regulatory.
    result: clear | potential_match | confirmed_match | unavailable | expired | idv_failed.
    Evidence is mandatory. A manual check also needs performed_by (REQ-035/092). A potential or
    confirmed match opens a hit that only an authorised human can disposition (DT-3)."""
    st = S(tool_context)
    if err := need_case(st):
        return err
    p, err = _party(st, party_id)
    if err:
        return err
    if check not in RECORDABLE:
        return {"status": "error", "message": f"check must be one of {RECORDABLE}"}
    if check == "fca_regulatory" and not policy().is_set("fca_regulatory_scope"):
        return {"status": "error", "message": "FCA regulatory check scope NOT CONFIGURED (OQ-01)"}
    if not evidence_ref:
        return {"status": "error", "message": "evidence required (REQ-033/035)"}
    try:
        o = ch.outcome(result)
    except ValueError as e:
        return {"status": "error", "message": str(e)}
    rec = dict(party_id=p["party_id"], party_name=p["name"], check=check, result=o["outcome"], tool_used=tool_used,
               evidence_ref=evidence_ref, manual=bool(manual), performed_by=performed_by or tool_context.agent_name,
               scope=scope, date=check_date or today(), list_version=None)
    if manual and (missing := ch.validate_manual({**rec, "performed_by": performed_by})):
        return {"status": "error", "message": "; ".join(missing)}
    append(st, "checks", rec, tool_context)
    if o["opens_hit"]:
        append(st, "hits_open", dict(party_id=p["party_id"], party_name=p["name"], check=check, result=o["outcome"],
                                     evidence_ref=evidence_ref), tool_context)
    # a halting outcome halts the case through its open hit (rules.checks.halted), not a shared flag
    return {"status": "ok", "party_id": p["party_id"], "dt3_action": o["action"], "case_effect": o["case_effect"],
            "hit_opened": o["opens_hit"]}


def request_hit_disposition(party_id: str, check: str, tool_context: ToolContext) -> dict:
    """HUMAN GATE: ask an authorised analyst to disposition one party's hit, by party_id. This never
    clears it (REQ-032)."""
    st = S(tool_context)
    p, err = _party(st, party_id)
    if err:
        return err
    item = f"hit disposition: {P.label(p)}/{check}"
    if item not in collect(st, "pending_human"):
        append(st, "pending_human", item, tool_context)
    return {"status": "pending_human", "party_id": p["party_id"],
            "message": "sent to authorised analyst; submission blocked until dispositioned"}


def check_register(tool_context: ToolContext) -> dict:
    """Every mandatory party × check from the DT-1 checklist with its status (complete, outstanding,
    open, reperform, hold, halted) and reason, plus open hits and CRA status (BR-D02, BR-D03).
    Each line names a party_id: use exactly that ID in every screening and record_check_result call.
    Two lines with the same name and different party_ids are different people."""
    st = S(tool_context)
    if not st.get("checklist"):
        return {"status": "error", "message": "build the requirement checklist first"}
    pol = policy()
    reg = ch.mandatory_register(st["checklist"], ch.parties_from_state(st))
    status = ch.register_status(reg, collect(st, "checks"), collect(st, "hits_open"), today(), pol,
                                bool(st.get("cra_recorded_by")))
    st["check_register"] = status
    summary = {k: sum(1 for s in status if s["status"] == k) for k in
               ("complete", "outstanding", "open", "reperform", "hold", "halted")}
    return {"status": "ok", "summary": summary, "register": status, "hits_open": collect(st, "hits_open"),
            "cra_recorded": bool(st.get("cra_recorded_by")), "policy_version": pol.version}

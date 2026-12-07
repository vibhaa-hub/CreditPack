"""Entity & Structure tools (P-03; REQ-020..024, BR-D01, BR-D10)."""
from google.adk.tools import ToolContext

from ..rules import parties as P
from ..rules.registry import compare_all
from ..ldu.services import adapters
from ._common import S, append, need_case, policy, today

ROLES = ("director", "shareholder", "ubo")


def record_party(name: str, role: str, tool_context: ToolContext, source: str = "",
                 party_id: str | None = None, ownership_pct: float | None = None, individual: bool | None = None,
                 dob: str | None = None, nationality: str | None = None, address: str | None = None,
                 company_number: str | None = None) -> dict:
    """Record a director, shareholder or ultimate beneficial owner the dealer supplied (REQ-009/010).
    role: director | shareholder | ubo. Each party gets a unique party_id (P-1, P-2, ...); every later
    step refers to the party by that ID, never by name. To add a role or details to a party already
    recorded (e.g. a director who is also a shareholder), pass its party_id. Give every identifier
    the dealer supplied: dob as YYYY-MM, nationality, address, company_number (for a company). Record
    only what the dealer supplied (request, application form), never details copied from the
    Companies House record: compare_with_registry checks the dealer's data against the registry and
    sets the officer ID itself when they match. The dealer itself is always party P-0 and is not
    recorded here. A name alone never identifies a party: a new party with the
    same name as an existing one and nothing to tell them apart is recorded separately and flagged as
    a possible duplicate for the case owner. individual: True for a person, False for a company."""
    st = S(tool_context)
    if err := need_case(st):
        return err
    if role not in ROLES:
        return {"status": "error", "message": f"role must be one of {ROLES}. The dealer itself is always party "
                                              f"{P.ENTITY_ID} and is not recorded with record_party"}
    if not source:
        return {"status": "error", "message": "no source: party would be unverified (BR-G03)"}
    if not (name or "").strip():
        return {"status": "error", "message": "name required"}
    cand = {k: v for k, v in dict(party_id=party_id, name=name.strip(), dob=dob, nationality=nationality,
                                  address=address, company_number=company_number).items() if v not in (None, "")}
    parties = [dict(p) for p in st.get("parties") or []]
    r = P.resolve(parties, cand)
    if r["action"] == "error":
        out = {"status": "error", "message": r["message"]}
        if "unknown party" in r["message"]:
            out["parties"] = P.roster(st)
        return out
    if r["action"] == "update":
        pid = r["party_id"]
        p = next(x for x in parties if x["party_id"] == pid)
        p["roles"] = sorted(set(p.get("roles") or []) | {role})
        for k in ("dob", "nationality", "address", "company_number"):
            if cand.get(k) and not p.get(k):
                p[k] = cand[k]
        if ownership_pct is not None:
            p["pct"] = ownership_pct
        if individual is not None:
            p["individual"] = bool(individual)
        p["sources"] = sorted(set(p.get("sources") or [p.get("source")]) | {source})
    else:
        pid, seq = P.next_id(st)
        st["party_seq"] = seq
        ind = individual if individual is not None else not (company_number or _looks_corporate(name))
        p = {**{k: v for k, v in cand.items() if k != "party_id"}, "party_id": pid, "roles": [role],
             "pct": ownership_pct, "individual": bool(ind), "source": source}
        parties.append(p)
    st["parties"] = parties
    out = {"status": "ok", "party_id": pid, "action": "updated" if r["action"] == "update" else "created",
           "parties": len(parties)}
    if r["possible_duplicates"]:
        dups = list(st.get("possible_duplicates") or [])
        for other in r["possible_duplicates"]:
            dups.append({"id": f"D-{len(dups) + 1}", "party_ids": [other, pid], "name": name.strip(),
                         "resolved_by": None, "outcome": None, "reason": None})
        st["possible_duplicates"] = dups
        out["possible_duplicate_of"] = r["possible_duplicates"]
        out["note"] = (f"{name} has the same name as {', '.join(r['possible_duplicates'])} and nothing tells them "
                       "apart: recorded as a separate party and flagged for the case owner. If it is the same "
                       "person, record it again with that party_id instead.")
    if "shareholder" in p["roles"] and not p["individual"]:
        out["note"] = (out.get("note", "") + f" {name} is corporate: record its beneficial owners (REQ-010)").strip()
    return out


def _looks_corporate(name: str) -> bool:
    n = name.lower()
    return any(w in n for w in (" ltd", " limited", " plc", " llp", " holdings", " group"))


def companies_house_lookup(registered_number: str, tool_context: ToolContext) -> dict:
    """Fetch the Companies House record (STUB data until the adapter exists). Unknown numbers are
    'unavailable': record a manual alternative with evidence (REQ-092)."""
    st = S(tool_context)
    rec = adapters.lookup("companies_house", registered_number=registered_number)["record"]   # external-adapters LDU
    if not rec:
        st["registry_record"] = {"registered_number": registered_number, "status": "unavailable",
                                 "retrieved": today(), "provider": "Companies House (STUB)"}
        return {"status": "unavailable", "message": "no registry record; manual alternative with evidence needed"}
    rec = {**rec, "retrieved": today(), "provider": "Companies House (STUB)"}
    st["registry_record"] = rec
    return {"status": "ok", "record": rec}


def compare_with_registry(tool_context: ToolContext) -> dict:
    """Compare the dealer-supplied entity, directors and shareholders (with %) against the registry
    record (REQ-020/021) and reconcile ownership (BR-D10). Stores every discrepancy as unresolved:
    only the case owner resolves them (BR-D01)."""
    st = S(tool_context)
    if err := need_case(st):
        return err
    reg = st.get("registry_record") or {}
    if not reg.get("entity"):
        return {"status": "error", "message": "no registry record to compare: run companies_house_lookup"}
    parties = [dict(p) for p in st.get("parties") or []]
    supplied = {"entity": {"name": st.get("dealer_name"), "registered_number": st.get("registered_number")},
                "directors": [p for p in parties if "director" in (p.get("roles") or [])],
                "shareholders": [p for p in parties if "shareholder" in (p.get("roles") or [])]}
    res = compare_all(supplied, reg, policy())
    for p in parties:                       # a confirmed link (officer ID, or name + DOB) is kept on the party
        if p["party_id"] in res["links"] and not p.get("ch_officer_id"):
            p["ch_officer_id"] = res["links"][p["party_id"]]
    st["parties"] = parties
    st["registry_discrepancies"] = [{**d, "resolved_by": None} for d in res["discrepancies"]]
    st["ownership"] = res["ownership"]
    return {"status": "ok", **res}


def record_verification(party_id: str, outcome: str, evidence_ref: str, tool_context: ToolContext) -> dict:
    """Record a verification outcome for one party, by party_id (P-0 is the dealer entity).
    Evidence is mandatory (REQ-024)."""
    st = S(tool_context)
    if not evidence_ref:
        return {"status": "error", "message": "evidence required"}
    p = P.find(st, party_id)
    if p is None:
        return P.unknown(st, party_id)
    append(st, "verifications", dict(party_id=p["party_id"], party_name=p["name"], outcome=outcome,
                                     evidence=evidence_ref, date=today()))
    return {"status": "ok", "party_id": p["party_id"]}

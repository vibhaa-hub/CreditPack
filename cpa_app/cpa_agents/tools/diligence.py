"""Due Diligence & Screening tools (P-04; REQ-025..037, DT-3, BR-P02/P03/P11, BR-D02).
No tool here can clear a hit: hits leave `hits_open` only through a recorded human decision."""
from google.adk.tools import ToolContext

from ..rules import checks as ch
from ..rules import parties as P
from ..ldu.services import adapters
from ._common import S, append, collect, collect_dict, need_case, policy, today, wkey

RECORDABLE = ("kyc", "aml", "sanctions", "idv", "adverse_media", "fca_regulatory")


def _normalise_evidence_items(items: list[dict] | None) -> list[dict]:
    out: list[dict] = []
    for raw in items or []:
        if not isinstance(raw, dict):
            continue
        source = str(raw.get("source") or "").strip()
        title = str(raw.get("title") or "").strip()
        url = str(raw.get("url") or "").strip()
        citation = str(raw.get("citation") or "").strip()
        dt = str(raw.get("date") or "").strip()
        if not (source or title or url or citation):
            continue
        item: dict = {"source": source or "External source", "title": title or citation or url}
        if url:
            item["url"] = url
        if citation:
            item["citation"] = citation
        if dt:
            item["date"] = dt
        out.append(item)
    return out


def _evidence_from_adverse_media(r: dict) -> list[dict]:
    provider = r.get("provider") or "Public Adverse Media"
    raw = []
    for h in r.get("hits") or []:
        if not isinstance(h, dict):
            continue
        raw.append({
            "source": h.get("source") or provider,
            "title": h.get("title") or "",
            "url": h.get("url") or "",
            "citation": h.get("citation") or "",
            "date": h.get("date") or "",
        })
    return _normalise_evidence_items(raw)


def _evidence_from_sanctions(r: dict) -> list[dict]:
    provider = r.get("provider") or "UK Sanctions List (FCDO/OFSI)"
    list_version = r.get("list_version") or ""
    source_url = r.get("source_url") or ""
    raw = []
    for m in r.get("matches") or []:
        if not isinstance(m, dict):
            continue
        parts = []
        if m.get("unique_id"):
            parts.append(f"ID {m['unique_id']}")
        if m.get("ofsi_id"):
            parts.append(f"OFSI {m['ofsi_id']}")
        if m.get("regime"):
            parts.append(f"Regime: {m['regime']}")
        if m.get("entity_type"):
            parts.append(str(m["entity_type"]))
        if m.get("matched_name") and m.get("matched_name") != m.get("primary_name"):
            parts.append(f"Matched alias: {m['matched_name']}")
        if m.get("score") is not None:
            parts.append(f"Score: {m['score']}")
        raw.append({
            "source": m.get("source") or provider,
            "title": m.get("primary_name") or m.get("matched_name") or m.get("name") or "Designated target",
            "url": m.get("url") or source_url,
            "citation": " · ".join(parts),
            "date": list_version if list_version and list_version != "UNAVAILABLE" else "",
        })
    return _normalise_evidence_items(raw)


def _cache_screening_evidence(st, tool_context: ToolContext, party_id: str, check: str,
                              evidence_items: list[dict], sources_searched: list[str]) -> None:
    k = wkey("_screening_evidence", tool_context)
    cache = dict(st.get(k) or {})
    cache[f"{party_id}:{check}"] = {
        "evidence_items": evidence_items,
        "sources_searched": [str(s) for s in (sources_searched or []) if s],
    }
    st[k] = cache


def _party(st, party_id):
    p = P.find(st, party_id)
    return (p, None) if p else (None, P.unknown(st, party_id))


def _identity(p: dict) -> dict:
    return {"name": p["name"], "dob": p.get("dob"), "nationality": p.get("nationality"),
            "individual": bool(p.get("individual")), "company_number": p.get("company_number")}


def sanctions_screen(party_id: str, tool_context: ToolContext) -> dict:
    """Screen one party, by party_id (from check_register; P-0 is the dealer entity), against the UK
    Sanctions List via external-adapters. The adapter receives the party's name with its date of
    birth, nationality and type, so a namesake is not mistaken for a listed person. Returns the
    result with list version, matched targets (if any) and date; then record it with
    record_check_result, passing the list_version."""
    st = S(tool_context)
    p, err = _party(st, party_id)
    if err:
        return err
    r = adapters.lookup("sanctions", party=_identity(p))              # external-adapters LDU
    provider = r.get("provider", "UK Sanctions List (FCDO/OFSI)")
    evidence_items = _evidence_from_sanctions(r)
    sources_searched = [provider] if r.get("result") != "unavailable" else []
    _cache_screening_evidence(st, tool_context, p["party_id"], "sanctions", evidence_items, sources_searched)
    out = {"status": "ok", "party_id": p["party_id"], "party_name": p["name"], "result": r["result"],
           "matched_on": r.get("matched_on", []), "identifiers_sent": r.get("identifiers_sent", []),
           "list_version": r.get("list_version", "UNAVAILABLE"),
           "provider": provider, "date": today()}
    if r.get("matches"):
        out["matches"] = r["matches"]
    if evidence_items:
        out["evidence_items"] = evidence_items
    return out


def adverse_media_search(party_id: str, tool_context: ToolContext) -> dict:
    """Public adverse-media and disqualification search for one party, by party_id, via
    external-adapters. A company is also searched on The Gazette by its company number. Any adverse
    signal returns potential_match with source references for human disposition."""
    st = S(tool_context)
    p, err = _party(st, party_id)
    if err:
        return err
    reg_num = (p.get("company_number") or "").strip()
    params = {"party": _identity(p), **({"registered_number": reg_num} if reg_num else {})}
    r = adapters.lookup("adverse_media", **params)                    # external-adapters LDU
    sources_searched = r.get("sources_searched", [])
    evidence_items = _evidence_from_adverse_media(r)
    _cache_screening_evidence(st, tool_context, p["party_id"], "adverse_media", evidence_items, sources_searched)
    out = {"status": "ok", "party_id": p["party_id"], "party_name": p["name"], "result": r["result"],
           "matched_on": r.get("matched_on", []), "identifiers_sent": r.get("identifiers_sent", []),
           "sources_searched": sources_searched,
           "provider": r.get("provider", "Public Adverse Media"), "date": today()}
    if reg_num:
        out["registered_number"] = reg_num
    if r.get("hits"):
        out["hits"] = r["hits"]
    if evidence_items:
        out["evidence_items"] = evidence_items
    return out


def record_check_result(party_id: str, check: str, result: str, tool_used: str, evidence_ref: str,
                        tool_context: ToolContext, manual: bool = False, performed_by: str = "",
                        scope: str = "", check_date: str = "", list_version: str = "",
                        evidence_items: list[dict] | None = None,
                        sources_searched: list[str] | None = None) -> dict:
    """Record one check for one party, by party_id exactly as check_register lists it (REQ-033);
    a name is refused. check: kyc | aml | sanctions | idv | adverse_media | fca_regulatory.
    For sanctions, pass the list_version sanctions_screen returned.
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
    cached = {} if manual else (collect_dict(st, "_screening_evidence").get(f"{p['party_id']}:{check}") or {})
    norm_items = _normalise_evidence_items(evidence_items) if evidence_items is not None else _normalise_evidence_items(cached.get("evidence_items"))
    norm_sources = ([str(s) for s in sources_searched if s]
                    if sources_searched is not None
                    else [str(s) for s in (cached.get("sources_searched") or []) if s])
    rec = dict(party_id=p["party_id"], party_name=p["name"], check=check, result=o["outcome"], tool_used=tool_used,
               evidence_ref=evidence_ref, manual=bool(manual), performed_by=performed_by or tool_context.agent_name,
               scope=scope, date=check_date or today(), list_version=list_version or None)
    if norm_items:
        rec["evidence_items"] = norm_items
    if norm_sources:
        rec["sources_searched"] = norm_sources
    if manual and (missing := ch.validate_manual({**rec, "performed_by": performed_by})):
        return {"status": "error", "message": "; ".join(missing)}
    append(st, "checks", rec, tool_context)
    if o["opens_hit"]:
        hit_rec = dict(party_id=p["party_id"], party_name=p["name"], check=check, result=o["outcome"],
                       evidence_ref=evidence_ref)
        if norm_items:
            hit_rec["evidence_items"] = norm_items
        if norm_sources:
            hit_rec["sources_searched"] = norm_sources
        append(st, "hits_open", hit_rec, tool_context)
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

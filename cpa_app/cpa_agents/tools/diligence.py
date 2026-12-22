"""Due Diligence & Screening tools (P-04; REQ-025..037, DT-3, BR-P02/P03/P11, BR-D02).
No tool here can clear a hit: hits leave `hits_open` only through a recorded human decision."""
from google.adk.tools import ToolContext

from ..rules import checks as ch
from ..rules import parties as P
from ..rules.registry import norm_ym
from ..ldu.services import adapters
from ..rules import applicability as dt1
from ._common import merged_view, S, append, collect, collect_dict, need_case, policy, today, wkey

RECORDABLE = ("kyc", "aml", "sanctions", "idv", "adverse_media", "fca_regulatory")


def _party(st, party_id):
    p = P.find(st, party_id)
    return (p, None) if p else (None, P.unknown(st, party_id))


def _cache_screening_evidence(st, tool_context: ToolContext, party_id: str, check: str,
                              evidence_items: list[dict], sources_searched: list[str]) -> None:
    k = wkey("_screening_evidence", tool_context)
    cache = dict(st.get(k) or {})
    cache[f"{party_id}:{check}"] = {
        "evidence_items": evidence_items,
        "sources_searched": [str(s) for s in (sources_searched or []) if s],
    }
    st[k] = cache


def _covered(st, pid, kind):
    if not st.get("dt1_version"):
        return None
    marker = (st.get("checklist") or {}).get("media" if kind == "adverse_media" else "checks")
    if marker != "C" and set(st.get("case_types") or []) != {dt1.DIRECTOR}:
        return None
    assessment = dt1.resolve(merged_view(st), policy(), today())
    row = assessment["items"].get(f"{pid}/{kind}", {})
    if row.get("decision") == "REUSE":
        return {"status": "skipped", "reason": "current approved evidence", "item": row,
                "source": assessment["source"]}


def sanctions_screen(party_id: str, tool_context: ToolContext) -> dict:
    """Screen one party, by party_id (from check_register; P-0 is the dealer entity), against the UK
    Sanctions List via external-adapters. Requires the party's official name to be resolved first:
    while `name_resolved` is False (unresolved Companies House discrepancy), screening is blocked so
    an unverified or misspelled name is never marked clear."""
    st = S(tool_context)
    if (covered := _covered(st, party_id.strip().upper(), "sanctions")):
        return covered
    p, err = _party(st, party_id)
    if err:
        return err
    if p.get("dismissed"):
        return {"status": "skipped", "party_id": p["party_id"], "message": "party dismissed as not active"}
    if p.get("name_resolved") is False:
        return {
            "status": "blocked",
            "party_id": p["party_id"],
            "party_name": p["name"],
            "message": (
                f"official name for {p['name']} ({p['party_id']}) is unresolved — Onboarding Analyst must resolve "
                "the Companies House discrepancy on the Evidence tab before UK Sanctions screening can run"
            ),
        }
    r = adapters.lookup("sanctions", party=ch.party_screening_identity(p))     # external-adapters LDU
    provider = r.get("provider", "UK Sanctions List (FCDO/OFSI)")
    evidence_items = ch.evidence_from_sanctions(r)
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
    if (covered := _covered(st, party_id.strip().upper(), "adverse_media")):
        return covered
    p, err = _party(st, party_id)
    if err:
        return err
    if p.get("dismissed"):
        return {"status": "skipped", "party_id": p["party_id"], "message": "party dismissed as not active"}
    reg_num = (p.get("company_number") or "").strip()
    params = {"party": ch.party_screening_identity(p), **({"registered_number": reg_num} if reg_num else {})}
    r = adapters.lookup("adverse_media", **params)                    # external-adapters LDU
    sources_searched = r.get("sources_searched", [])
    evidence_items = ch.evidence_from_adverse_media(r)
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
    """Record one automated check for one party, by party_id exactly as check_register lists it (REQ-033);
    a name is refused. check: kyc | aml | sanctions | idv | adverse_media | fca_regulatory.
    For sanctions, pass the list_version sanctions_screen returned.
    result: clear | potential_match | confirmed_match | unavailable | expired | idv_failed.
    Evidence is mandatory. Agents must always leave `manual=False` (human manual checks are recorded
    exclusively in the Workbench UI). For directors/parties P-1..P-n, kyc, aml, and idv require human
    manual verification (`unavailable`); only the corporate entity P-0 can be cleared automatically
    for kyc and aml when verified active on Companies House. A potential or confirmed match opens a
    hit that only an authorised human can disposition (DT-3)."""
    st = S(tool_context)
    if result.strip().lower() in ("clear", "unavailable") and (covered := _covered(st, party_id.strip().upper(), check)):
        return covered
    if err := need_case(st):
        return err
    p, err = _party(st, party_id)
    if err:
        return err
    if check not in RECORDABLE:
        return {"status": "error", "message": f"check must be one of {RECORDABLE}"}
    if check == "fca_regulatory" and not policy().is_set("fca_regulatory_scope"):
        return {"status": "error", "message": "FCA regulatory check scope NOT CONFIGURED (OQ-01)"}

    agent_caller = str(getattr(tool_context, "agent_name", "") or "").strip()
    # Agents can never record human `manual=True` checks (prevents fake `complete · manual` statuses)
    if manual and (
        agent_caller.startswith("dd_")
        or (performed_by and (ch.is_agent_actor(performed_by) or performed_by.strip().lower() == agent_caller.lower()))
    ):
        manual = False
        performed_by = ""

    if check == "sanctions" and not manual and p.get("name_resolved") is False:
        return {
            "status": "error",
            "message": (
                f"cannot record automated sanctions result while official name for {p['name']} ({p['party_id']}) "
                "is unresolved — Onboarding Analyst must resolve Companies House discrepancy first"
            ),
        }
    if not evidence_ref:
        return {"status": "error", "message": "evidence required (REQ-033/035)"}
    try:
        o = ch.outcome(result)
    except ValueError as e:
        return {"status": "error", "message": str(e)}

    # Enforce entity-only (P-0) automated KYC/AML vs mandatory manual human verification for P-1..P-n
    if not manual and agent_caller == "dd_identity_agent" and (tool_used or "").strip().lower() != "stub":
        if p["party_id"] != P.ENTITY_ID and check in ("kyc", "aml", "idv") and o["outcome"] == "clear":
            o = ch.outcome("unavailable")
            evidence_ref = f"{evidence_ref} (director/party {check} requires manual human verification in Workbench)"
        elif p["party_id"] == P.ENTITY_ID and check in ("kyc", "aml") and o["outcome"] == "clear":
            reg_rec = st.get("registry_record") or {}
            entity_ok = (
                reg_rec.get("status") == "active"
                and not reg_rec.get("has_insolvency_history")
                and st.get("entity_name_resolved", True) is not False
            )
            if not entity_ok:
                o = ch.outcome("unavailable")
    cached = {} if manual else (collect_dict(st, "_screening_evidence").get(f"{p['party_id']}:{check}") or {})
    norm_items = (ch.normalise_evidence_items(evidence_items)
                  if evidence_items is not None
                  else ch.normalise_evidence_items(cached.get("evidence_items")))
    norm_sources = ([str(s) for s in sources_searched if s]
                    if sources_searched is not None
                    else [str(s) for s in (cached.get("sources_searched") or []) if s])
    rec = dict(party_id=p["party_id"], party_name=p["name"], check=check, result=o["outcome"], tool_used=tool_used,
               evidence_ref=evidence_ref, manual=bool(manual), performed_by=performed_by or tool_context.agent_name,
               scope=scope, date=check_date or today(), list_version=list_version or None)
    if check in ("sanctions", "adverse_media") and not manual:
        rec["screened_name"] = p["name"]
        rec["screened_dob"] = norm_ym(p.get("dob"))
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
    view = merged_view(st)
    assessment = dt1.resolve(view, pol, today())
    status = dt1.register_status(view, pol, today(), assessment)
    st["check_register"] = status
    summary = {k: sum(1 for s in status if s["status"] == k) for k in
               ("complete", "outstanding", "open", "reperform", "hold", "halted")}
    return {"status": "ok", "summary": summary, "register": status, "hits_open": collect(st, "hits_open"),
            "cra_recorded": any(r["check"] == "cra" and r["status"] == "complete" for r in status), "policy_version": pol.version}

"""Due diligence check rules: mandatory register (REQ-025..031 from DT-1 × parties), DT-3 outcome
to action and case effect, re-performance on expiry (BR-P11) and manual alternatives (REQ-035/092).
Hits are never cleared here: only a recorded human disposition clears a hit (REQ-032, BR-P03)."""
from .parties import party_list
from .policy import Policy
from .registry import norm_name, norm_ym
from .validity import assess


CHECK_TYPES = ("kyc", "aml", "sanctions", "idv", "adverse_media", "fca_regulatory")
CHECK_VALIDITY_CLASS = {"kyc": "kyc", "aml": "aml", "sanctions": "sanctions_screening", "idv": "idv_result", "adverse_media": "adverse_media"}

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
    """Entity (P-0) plus every active recorded director, shareholder and UBO, one entry per party ID
    (BR-D02: all are screened; dismissed non-parties are excluded). Two parties with the same name are two entries."""
    out: list[dict] = []
    for p in party_list(state):
        if p.get("dismissed"):
            continue
        row = {"party_id": p["party_id"], "name": p["name"], "role": ", ".join(p.get("roles") or []),
               "individual": bool(p.get("individual"))}
        if "name_resolved" in p:
            row["name_resolved"] = p.get("name_resolved")
        if p.get("dob"):
            row["dob"] = p.get("dob")
        out.append(row)
    return out


def mandatory_register(checklist: dict, parties: list[dict]) -> list[dict]:
    """Which check each party needs, from the DT-1 markers. 'R' = required; 'C' = conditional
    (delta only: required for new or changed parties, or when the earlier result expired).
    Lines are keyed by party ID; `party` is the display name only."""
    out = []
    checks_marker, media_marker = checklist.get("checks"), checklist.get("media")

    def line(p, chk, marker):
        item_line = {"party_id": p["party_id"], "party": p["name"], "role": p["role"], "check": chk, "marker": marker,
                     "item": f"{p['party_id']}/{chk}"}
        if "name_resolved" in p:
            item_line["name_resolved"] = p.get("name_resolved")
        if p.get("dob"):
            item_line["dob"] = p.get("dob")
        return item_line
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


def is_agent_actor(name: str | None) -> bool:
    """True when `name` identifies an automated agent/system actor rather than a human verifier."""
    s = (str(name or "")).strip().lower()
    return bool(s) and (s.endswith("_agent") or s in ("agent", "system"))


def validate_manual(record: dict) -> list[str]:
    """REQ-035/092: a manual check or manual alternative needs a human performer, evidence and source."""
    missing = [f for f in ("performed_by", "evidence_ref", "tool_used") if not record.get(f)]
    errs = [f"manual check missing {m}" for m in missing]
    if record.get("performed_by") and is_agent_actor(record.get("performed_by")):
        errs.append("manual check cannot be performed by an agent")
    return errs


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
        if line["check"] == "sanctions" and line.get("name_resolved") is False:
            if rec is not None and (line["party_id"], line["check"]) in open_keys:
                o = outcome(rec["result"])
                st.update(status="halted" if o["halts_case"] else "hold", reason=o["case_effect"])
            else:
                st.update(
                    status="open",
                    reason=(
                        f"Awaiting official name resolution for {line['party']} ({line['party_id']}) "
                        "by Onboarding Analyst on Evidence tab before UK Sanctions screening"
                    ),
                )
            status.append(st)
            continue
        if rec is None:
            st.update(status="outstanding",
                      reason=f"{line['check']} not performed for {line['party']} ({line['party_id']})")
        else:
            o = outcome(rec["result"])
            identity_changed = (
                line["check"] in ("sanctions", "adverse_media")
                and not rec.get("manual")
                and bool(rec.get("screened_name"))
                and (
                    norm_name(rec.get("screened_name") or "") != norm_name(line["party"] or "")
                    or (
                        "screened_dob" in rec
                        and norm_ym(rec.get("screened_dob")) != norm_ym(line.get("dob"))
                    )
                )
            )
            if (line["party_id"], line["check"]) in open_keys:
                st.update(status="halted" if o["halts_case"] else "hold", reason=o["case_effect"])
            elif identity_changed:
                st.update(status="reperform",
                          reason=f"{line['check']} needs re-screening: official name or DOB updated since screening")
            elif o["state_effect"] == "complete" or (rec.get("manual") and not validate_manual(rec)
                                                    and o["outcome"] == "unavailable"):
                vc = CHECK_VALIDITY_CLASS.get(line["check"])
                v = assess(vc, rec.get("date"), as_at, policy) if vc else None
                if v and v["stale"]:
                    st.update(status="reperform", reason=f"{line['check']} expired: {v['action']} (BR-P11)")
                else:
                    st.update(status="complete", reason=None, manual=bool(rec.get("manual")))
            elif o["outcome"] in ("potential_match", "confirmed_match"):
                if identity_changed:
                    st.update(status="reperform",
                              reason=f"{line['check']} needs re-screening: official name or DOB updated since screening")
                else:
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


# ---------- structured screening evidence & deterministic party screening helpers ----------
def party_screening_identity(p: dict) -> dict:
    out = {
        "name": p["name"],
        "dob": p.get("dob"),
        "nationality": p.get("nationality"),
        "individual": bool(p.get("individual")),
        "company_number": p.get("company_number"),
    }
    aliases = [str(a).strip() for a in (p.get("aliases") or []) if a and str(a).strip()]
    if aliases:
        out["aliases"] = aliases
    return out


def normalise_evidence_items(items: list[dict] | None) -> list[dict]:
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


def evidence_from_adverse_media(r: dict) -> list[dict]:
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
    return normalise_evidence_items(raw)


def evidence_from_sanctions(r: dict) -> list[dict]:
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
        dobs = m.get("dobs") or ([m["dob"]] if m.get("dob") else [])
        if dobs:
            parts.append(f"DOB: {', '.join(str(x) for x in dobs)}")
        nats = m.get("nationalities") or ([m["nationality"]] if m.get("nationality") else [])
        if nats:
            parts.append(f"Nationality: {', '.join(str(x) for x in nats)}")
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
    return normalise_evidence_items(raw)


def run_automated_screening_for_party(party: dict, checklist: dict, lookup_fn, performed_by: str,
                                      as_at: str) -> tuple[list[dict], list[dict]]:
    """Deterministically execute UK Sanctions and Adverse Media checks for a resolved `party` via
    `lookup_fn` (e.g. `adapters.lookup`), returning `(new_check_records, new_open_hits)`."""
    new_checks: list[dict] = []
    new_hits: list[dict] = []
    ident = party_screening_identity(party)
    pid, pname = party["party_id"], party["name"]
    screened_dob = norm_ym(party.get("dob"))

    if checklist.get("checks") in ("R", "C"):
        sr = lookup_fn("sanctions", party=ident)
        so = outcome(sr["result"])
        s_provider = sr.get("provider", "UK Sanctions List (FCDO/OFSI)")
        s_lv = sr.get("list_version") or None
        s_items = evidence_from_sanctions(sr)
        s_sources = [s_provider] if sr.get("result") != "unavailable" else []
        aliases_note = f" (aliases: {', '.join(ident['aliases'])})" if ident.get("aliases") else ""
        matched_note = f"; matched_on: {', '.join(sr.get('matched_on') or [])}" if sr.get("matched_on") else ""
        s_ref = (f"sanctions_screen {pid} {as_at} ({s_provider}, {s_lv or 'UNAVAILABLE'}): "
                 f"screened '{pname}'{aliases_note} -> {so['outcome']}{matched_note}")
        s_rec: dict = dict(
            party_id=pid, party_name=pname, check="sanctions", result=so["outcome"],
            tool_used="sanctions_screen", evidence_ref=s_ref, manual=False,
            performed_by=performed_by, scope="", date=as_at,
            list_version=s_lv if s_lv != "UNAVAILABLE" else None,
            screened_name=pname, screened_dob=screened_dob,
        )
        if s_items:
            s_rec["evidence_items"] = s_items
        if s_sources:
            s_rec["sources_searched"] = s_sources
        new_checks.append(s_rec)
        if so["opens_hit"]:
            s_hit: dict = dict(party_id=pid, party_name=pname, check="sanctions",
                               result=so["outcome"], evidence_ref=s_ref)
            if s_items:
                s_hit["evidence_items"] = s_items
            if s_sources:
                s_hit["sources_searched"] = s_sources
            new_hits.append(s_hit)

    if checklist.get("media") in ("R", "C"):
        reg_num = (party.get("company_number") or "").strip()
        m_params = {"party": ident, **({"registered_number": reg_num} if reg_num else {})}
        mr = lookup_fn("adverse_media", **m_params)
        mo = outcome(mr["result"])
        m_provider = mr.get("provider", "Public Adverse Media")
        m_items = evidence_from_adverse_media(mr)
        m_sources = [str(s) for s in (mr.get("sources_searched") or []) if s]
        aliases_note = f" (aliases: {', '.join(ident['aliases'])})" if ident.get("aliases") else ""
        m_ref = (f"adverse_media_search {pid} {as_at} ({m_provider}): "
                 f"screened '{pname}'{aliases_note} -> {mo['outcome']}; "
                 f"sources: {', '.join(m_sources) or 'none'}")
        m_rec: dict = dict(
            party_id=pid, party_name=pname, check="adverse_media", result=mo["outcome"],
            tool_used="adverse_media_search", evidence_ref=m_ref, manual=False,
            performed_by=performed_by, scope="", date=as_at, list_version=None,
            screened_name=pname, screened_dob=screened_dob,
        )
        if m_items:
            m_rec["evidence_items"] = m_items
        if m_sources:
            m_rec["sources_searched"] = m_sources
        new_checks.append(m_rec)
        if mo["opens_hit"]:
            m_hit: dict = dict(party_id=pid, party_name=pname, check="adverse_media",
                               result=mo["outcome"], evidence_ref=m_ref)
            if m_items:
                m_hit["evidence_items"] = m_items
            if m_sources:
                m_hit["sources_searched"] = m_sources
            new_hits.append(m_hit)

    return new_checks, new_hits

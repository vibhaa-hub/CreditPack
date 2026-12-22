"""Human gate actions (design decisions 3-4, Arch 3.4). Each action: permission check, prerequisite
check (the data the approver saw must still be current), then one audited human decision.
Returns (ok, message). Pure state logic lives here so it can be tested without HTTP."""
import hashlib
import json
from datetime import date

from cpa_agents.ldu.services import adapters
from cpa_agents.rules import checks as ch
from cpa_agents.rules import parties as P
from cpa_agents.rules import reconcile, applicability as dt1, registry_reuse
from cpa_agents.rules.gate import evaluate
from cpa_agents.rules.policy import load_policy
from cpa_agents.rules.registry import norm_name, norm_ym, official_record_for_officer_id
from cpa_agents.store import get_store
from cpa_agents.store.runtime import raise_credit_query, record_human_decision, resolve_credit_query

from .permissions import can
from .runner import APP, USER
from .users import actor


def prereq_hash(data) -> str:
    """Fingerprint of the prerequisite data shown with an approval form (ARCH-H09)."""
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()[:20]


# prerequisite data per action, computed from current state (what the approver must see)
def prerequisites(action: str, st: dict, **kw) -> dict:
    if action == "disposition_hit":
        hit = (st.get("hits_open") or [])[int(kw["idx"])]
        recs = [c for c in st.get("checks") or [] if c.get("party_id") == hit.get("party_id")
                and c["check"] == hit["check"]]
        return {"hit": hit, "party": P.find(st, hit.get("party_id")), "check_records": recs,
                "prior_dispositions": [x for x in st.get("hit_dispositions") or []
                                       if x.get("party_id") == hit.get("party_id")]}
    if action == "resolve_duplicate_party":
        dup = (st.get("possible_duplicates") or [])[int(kw["idx"])]
        return {"duplicate": dup, "parties": [P.find(st, pid) for pid in dup["party_ids"]],
                "checks": [c for c in st.get("checks") or [] if c.get("party_id") in dup["party_ids"]]}
    if action == "resolve_discrepancy":
        disc_item = (st.get("registry_discrepancies") or [])[int(kw["idx"])]
        return {"discrepancy": disc_item,
                "party": P.find(st, disc_item.get("party_id")) if disc_item.get("party_id") else None,
                "registry_record": st.get("registry_record")}
    if action == "explain_difference":
        item = next(i for i in reconcile.run(st, load_policy()) if i["key"] == kw["key"])
        return {"item": {k: item[k] for k in ("key", "kind", "description", "values", "difference", "tolerance")}}
    if action == "review_section":
        sec = (st.get("sections") or {})[kw["section"]]
        return {"section": kw["section"], "text": sec.get("text"), "evidence": sec.get("evidence"),
                "version": sec.get("version"), "critic": [f for f in st.get("critic_findings") or []
                                                         if f["section"] == kw["section"]]}
    if action == "authorise_pricing":
        return {"lending_request": st.get("lending_request"), "measures": st.get("measures"),
                "security": st.get("security")}
    if action == "confirm_terms":
        return dt1.resolve(st, load_policy(), date.today().isoformat())["activities"].get("request", {})
    if action == "authorise_submission":
        g = evaluate(st, load_policy(), date.today().isoformat())
        return {"applicability": g["applicability"], "gate": g["result"], "gaps": g["gaps"], "completeness": g["completeness"]["display"],
                "sections": {k: v.get("version") for k, v in (st.get("sections") or {}).items()}}
    if action in ("record_cra", "record_manual_check"):
        today, policy = date.today().isoformat(), load_policy()
        view = {**st, "checklist": st.get("checklist") or {}}
        return {"register": dt1.register_status(view, policy, today, dt1.resolve(view, policy, today))}
    return {}


REGISTRY_OUTCOMES = ("matches supplied details", "differences found")


def _missing(f: dict, *keys) -> str:
    return ", ".join(k for k in keys if not (f.get(k) or "").strip())


def _doc_ref(doc: dict) -> dict:
    return {k: doc.get(k) for k in ("doc_id", "filename", "sha256")}


def _document_and_date(st: dict, f: dict, date_key: str, what: str, label: str):
    """The case document named by doc_id, and a YYYY-MM-DD date that is not in the future: (doc, iso, problem)."""
    doc = next((d for d in st.get("documents") or [] if d.get("doc_id") == f["doc_id"]), None)
    if doc is None:
        return None, None, f"choose one of this case's documents - upload {what} first"
    try:
        d = date.fromisoformat(f[date_key].strip())
    except ValueError:
        return None, None, f"{label} must be YYYY-MM-DD"
    if d > date.today():
        return None, None, f"the {label} cannot be in the future"
    return doc, d.isoformat(), None


class Gates:
    def __init__(self, sessions):
        self.sessions = sessions

    async def state(self, sid: str) -> dict:
        from cpa_agents.tools._common import merged_view
        s = await self.sessions.get_session(app_name=APP, user_id=USER, session_id=sid)
        return merged_view(s.state) if s else {}

    async def _decide(self, sid, user, role, delta, label):
        await record_human_decision(self.sessions, APP, USER, sid, actor(user, role), delta, label)

    def _denied(self, sid, user, action, reason):
        get_store().append_event(sid or "workbench", "human", actor(user) if user else "anonymous", "access_denied",
                                 detail={"action": action, "reason": reason})

    async def act(self, sid: str, user: dict, action: str, form: dict) -> tuple[bool, str]:
        st = await self.state(sid)
        d = can(user, action, st)
        if not d:
            self._denied(sid, user, action, d.reason)
            return False, f"{d.reason} - {d.action}"
        if form.get("_prereq") is not None or action in ("disposition_hit", "resolve_discrepancy", "review_section",
                                                         "explain_difference", "authorise_pricing",
                                                         "authorise_submission", "confirm_terms", "resolve_duplicate_party"):
            try:
                expected = prereq_hash(prerequisites(action, st, **{k: form[k] for k in ("idx", "section", "key")
                                                                    if k in form}))
            except (IndexError, KeyError, ValueError, StopIteration):
                return False, "that item no longer exists - reload the page"
            if form.get("_prereq") != expected:
                get_store().append_event(sid, "human", actor(user, d.role), "process_failure",
                                         detail={"action": action, "reason": "approval prerequisites not current (ARCH-H09)"})
                return False, "the information shown has changed since you opened it - reload and review again (ARCH-H09)"
        handler = getattr(self, f"_{action}", None)
        if handler is None:
            return False, f"no handler for {action}"
        return await handler(sid, user, d.role, st, form)

    # ---------- checks and hits ----------
    async def _disposition_hit(self, sid, user, role, st, f):
        if not (f.get("rationale") or "").strip():
            return False, "a rationale is required (REQ-032)"
        hits = list(st.get("hits_open") or [])
        hit = hits.pop(int(f["idx"]))
        disp = {**hit, "disposition": f.get("disposition"), "rationale": f["rationale"].strip(), "by": actor(user, role)}
        delta = {"hits_open": hits, "hit_dispositions": (st.get("hit_dispositions") or []) + [disp]}
        if f.get("disposition") == "true match":
            delta["case_halted"] = True
            delta["hits_open"] = hits + [hit]          # a true match stays open: escalated, case halted
        else:
            # a cleared confirmed match does not un-halt by itself unless no other halting hit remains
            if st.get("case_halted") and not any(h.get("result") == "confirmed_match" for h in hits):
                delta["case_halted"] = False
        who = f"{hit.get('party_name') or hit.get('party')} ({hit.get('party_id')})"
        await self._decide(sid, user, role, delta, f"hit {who}/{hit['check']}: {f.get('disposition')}")
        return True, "disposition recorded"

    async def _record_cra(self, sid, user, role, st, f):
        if not (f.get("outcome") and (f.get("basis") or "").strip()):
            return False, "CRA outcome and basis are required (REQ-029)"
        await self._decide(sid, user, role, {"cra_recorded_by": actor(user, role),
                                             "cra": {"outcome": f["outcome"], "basis": f["basis"].strip(),
                                                     "date": date.today().isoformat()}},
                           f"CRA recorded: {f['outcome']}")
        return True, "CRA recorded"

    async def _record_manual_check(self, sid, user, role, st, f):
        need = [k for k in ("party_id", "check", "result", "evidence_ref", "tool_used") if not (f.get(k) or "").strip()]
        if need:
            return False, f"missing {', '.join(need)} (REQ-035)"
        p = P.find(st, f["party_id"])
        if p is None:
            ids = ", ".join(P.label(x) for x in P.party_list(st))
            return False, f"unknown party {f['party_id']!r}: choose one of {ids}"
        try:
            o = ch.outcome(f["result"])
        except ValueError as e:
            return False, str(e)
        rec = dict(party_id=p["party_id"], party_name=p["name"], check=f["check"], result=o["outcome"],
                   tool_used=f["tool_used"], evidence_ref=f["evidence_ref"], manual=True,
                   performed_by=actor(user, role), date=date.today().isoformat())
        delta = {"checks": (st.get("checks") or []) + [rec]}
        if o["opens_hit"]:
            delta["hits_open"] = (st.get("hits_open") or []) + [dict(party_id=p["party_id"], party_name=p["name"],
                                                                     check=f["check"], result=o["outcome"])]
        await self._decide(sid, user, role, delta, f"manual {f['check']} for {P.label(p)}: {o['outcome']}")
        return True, "check recorded"

    async def _record_credit_report(self, sid, user, role, st, f):
        """REQ-092: a credit report the case owner uploaded (Experian, Equifax or another source) becomes the
        case's credit reference result, linked to the stored file. Its age counts from the report's own date."""
        need = _missing(f, "doc_id", "provider", "report_date", "result")
        if need:
            return False, f"missing {need} (REQ-092: a manual credit result needs its report)"
        doc, report_date, problem = _document_and_date(st, f, "report_date", "the credit report", "report date")
        if problem:
            return False, problem
        provider, result = f["provider"].strip(), f["result"].strip()
        who = actor(user, role)
        rec = {"basis": "manual_report", "provider": provider, "as_at": report_date,
               "retrieved": date.today().isoformat(), "result": result,
               "note": (f.get("note") or "").strip() or None,
               "document": _doc_ref(doc), "recorded_by": who,
               "evidence_items": [{"source": provider, "title": doc.get("filename") or f["doc_id"],
                                   "citation": result, "date": report_date}]}
        await self._decide(sid, user, role, {"credit_reference": rec},
                           f"credit report recorded: {provider} dated {report_date} ({doc.get('filename')})")
        return True, "credit report recorded"

    async def _record_registry_verification(self, sid, user, role, st, f):
        """REQ-092: the registry lookup was unavailable, so the Onboarding Analyst checks the register another way
        and records it with evidence. Kept apart from registry_record, which every lookup rewrites."""
        need = _missing(f, "doc_id", "source", "checked_date", "outcome", "details")
        if need:
            return False, f"missing {need} (REQ-092: a manual registry verification needs its evidence)"
        if f["outcome"] not in REGISTRY_OUTCOMES:
            return False, f"outcome must be one of: {', '.join(REGISTRY_OUTCOMES)}"
        doc, checked, problem = _document_and_date(st, f, "checked_date", "the registry evidence", "checked date")
        if problem:
            return False, problem
        rec = {"basis": "manual_verification", "source": f["source"].strip(), "as_at": checked,
               "outcome": f["outcome"], "details": f["details"].strip(), "document": _doc_ref(doc),
               "recorded_by": actor(user, role), "recorded_on": date.today().isoformat()}
        await self._decide(sid, user, role, {"registry_verification": rec},
                           f"registry verification recorded: {rec['outcome']} ({doc.get('filename')})")
        return True, "registry verification recorded"

    async def _record_consent(self, sid, user, role, st, f):
        """REQ-012: consent to searches seen on an uploaded document, recorded by the case owner when the
        document agent did not capture it. One information item, linked to the document."""
        need = _missing(f, "doc_id", "consent_date")
        if need:
            return False, f"missing {need} (REQ-012: consent needs the document it is given in)"
        doc, given, problem = _document_and_date(st, f, "consent_date", "the document holding the consent",
                                                 "consent date")
        if problem:
            return False, problem
        who = actor(user, role)
        item = {"info_class": "consent", "value": (f.get("value") or "").strip() or "consent to searches given",
                "source": doc.get("filename") or f["doc_id"], "provider": who, "as_at": given,
                "received": date.today().isoformat(), "confidence": "high", "doc_id": doc.get("doc_id"),
                "recorded_by": who}
        await self._decide(sid, user, role, {"info_items": (st.get("info_items") or []) + [item]},
                           f"consent recorded from {item['source']} dated {given}")
        return True, "consent recorded"

    # ---------- entity ----------
    async def _resolve_discrepancy(self, sid, user, role, st, f):
        resolution = (f.get("resolution") or "").strip()
        if not resolution:
            return False, "a resolution is required (BR-D01)"
        disc = [dict(x) for x in (st.get("registry_discrepancies") or [])]
        i = int(f["idx"])
        if disc[i].get("resolved_by"):
            return False, "this registry discrepancy is already resolved"

        who = actor(user, role)
        as_at = date.today().isoformat()
        target = disc[i]
        pid = target.get("party_id")
        parties = [dict(p) for p in (st.get("parties") or [])]
        party_seq = int(st.get("party_seq") or 0)
        p_idx = next((ix for ix, x in enumerate(parties) if x.get("party_id") == pid), None) if pid else None
        candidates = list(target.get("candidate_records") or [])
        reg = st.get("registry_record") or {}
        parties_to_screen: list[dict] = []

        def _ensure_unchosen_candidates_added(chosen_officer_id: str | None = None):
            nonlocal party_seq
            for cand in candidates:
                cid = cand.get("officer_id")
                cname = (cand.get("name") or "").strip()
                if not cname:
                    continue
                if chosen_officer_id and cid and str(cid).upper() == str(chosen_officer_id).upper():
                    continue
                already = any(
                    (cid and p.get("ch_officer_id") and str(p["ch_officer_id"]).upper() == str(cid).upper())
                    or (not p.get("dismissed")
                        and norm_name(p.get("name") or "") == norm_name(cname)
                        and norm_ym(p.get("dob")) == norm_ym(cand.get("dob")))
                    for p in parties
                )
                if already:
                    continue
                raw_off = official_record_for_officer_id(reg, cid) if cid else None
                if raw_off and raw_off.get("corporate"):
                    continue
                new_pid, party_seq = P.next_id({"party_seq": party_seq, "parties": parties})
                new_party: dict = {
                    "party_id": new_pid,
                    "name": cname,
                    "roles": [cand.get("role") or ("shareholder" if target.get("field") == "shareholder" else "director")],
                    "pct": None,
                    "individual": True,
                    "source": "Companies House",
                    "name_resolved": True,
                }
                if cid:
                    new_party["ch_officer_id"] = cid
                if cand.get("dob"):
                    new_party["dob"] = cand["dob"]
                if cand.get("nationality"):
                    new_party["nationality"] = cand["nationality"]
                parties.append(new_party)
                parties_to_screen.append(new_party)

        mode = (f.get("mode") or "").strip()
        if p_idx is not None:
            party = parties[p_idx]
            if not mode:
                if candidates:
                    mode = "adopt_ch"
                elif party.get("name_resolved") is True:
                    mode = "acknowledge"
                else:
                    mode = "manual_evidence"

            if mode == "adopt_ch":
                if not candidates:
                    return False, "no Companies House candidate record available; use manual identity entry with evidence or dismiss"
                cand = None
                if f.get("candidate_officer_id"):
                    want = str(f["candidate_officer_id"]).strip().upper()
                    cand = next((c for c in candidates if str(c.get("officer_id") or "").upper() == want), None)
                if cand is None:
                    try:
                        c_idx = int(f.get("candidate_idx", 0))
                        cand = candidates[c_idx]
                    except (TypeError, ValueError, IndexError):
                        return False, "select a valid Companies House candidate record"
                raw_off = official_record_for_officer_id(reg, cand.get("officer_id") or "") or cand
                prev_name = (party.get("name") or "").strip()
                official_name = (raw_off.get("name") or cand.get("name") or prev_name).strip()
                aliases = list(party.get("aliases") or [])
                if prev_name and prev_name != official_name and prev_name not in aliases:
                    aliases.append(prev_name)
                if aliases:
                    party["aliases"] = aliases
                party["name"] = official_name
                if raw_off.get("dob") or cand.get("dob"):
                    party["dob"] = raw_off.get("dob") or cand.get("dob")
                if raw_off.get("nationality") or cand.get("nationality"):
                    party["nationality"] = raw_off.get("nationality") or cand.get("nationality")
                if cand.get("officer_id"):
                    party["ch_officer_id"] = cand["officer_id"]
                party["name_resolved"] = True
                party["resolved_by_analyst"] = who
                party["resolution_mode"] = "adopt_ch"
                parties_to_screen.append(party)
                _ensure_unchosen_candidates_added(cand.get("officer_id"))

            elif mode == "manual_evidence":
                official_name = (f.get("official_name") or "").strip()
                evidence_ref = (f.get("evidence_ref") or "").strip()
                if not official_name or not evidence_ref:
                    return False, "official full name and documentary evidence reference are required for manual identity resolution"
                prev_name = (party.get("name") or "").strip()
                aliases = list(party.get("aliases") or [])
                if prev_name and prev_name != official_name and prev_name not in aliases:
                    aliases.append(prev_name)
                if aliases:
                    party["aliases"] = aliases
                party["name"] = official_name
                if (f.get("dob") or "").strip():
                    party["dob"] = f["dob"].strip()
                if (f.get("nationality") or "").strip():
                    party["nationality"] = f["nationality"].strip()
                party["identity_evidence_ref"] = evidence_ref
                party["name_resolved"] = True
                party["resolved_by_analyst"] = who
                party["resolution_mode"] = "manual_evidence"
                parties_to_screen.append(party)
                _ensure_unchosen_candidates_added(None)

            elif mode == "dismiss":
                party["dismissed"] = True
                party["dismissed_by"] = who
                party["dismissed_reason"] = resolution
                party["resolution_mode"] = "dismiss"
                _ensure_unchosen_candidates_added(None)

            elif mode == "acknowledge":
                pass
            else:
                return False, "mode must be adopt_ch, manual_evidence, or dismiss"

        elif mode == "dismiss" and target.get("registry_party_id"):
            rp_idx = next((ix for ix, x in enumerate(parties) if x.get("party_id") == target["registry_party_id"]), None)
            if rp_idx is not None:
                parties[rp_idx]["dismissed"] = True
                parties[rp_idx]["dismissed_by"] = who
                parties[rp_idx]["dismissed_reason"] = resolution

        disc[i] = {
            **target,
            "resolved_by": who,
            "resolution": resolution,
            **({"resolution_mode": mode} if mode else {}),
        }

        delta: dict = {"registry_discrepancies": disc}
        if parties != (st.get("parties") or []):
            delta["parties"] = parties
            # A recorded adoption uses a server-selected official candidate from the
            # refreshed list. Bind only that audited edit, never a pre-existing change.
            decision = st.get("registry_decision") or {}
            if (mode == "adopt_ch" and p_idx is not None and decision.get("action") == "TARGETED"
                    and decision.get("compared") and decision.get("roster") == registry_reuse.signature(st)
                    and official_record_for_officer_id(reg, parties[p_idx].get("ch_officer_id") or "")):
                delta["registry_decision"] = {**decision, "roster": registry_reuse.signature(delta)}
            if party_seq != int(st.get("party_seq") or 0):
                delta["party_seq"] = party_seq

        # Immediately run deterministic UK Sanctions & Adverse Media screening for newly resolved parties
        auto_screened_ids: list[str] = []
        if parties_to_screen:
            checklist = st.get("checklist") or {"checks": "R", "media": "R"}
            checks_list = list(st.get("checks") or [])
            hits_list = list(st.get("hits_open") or [])
            pending_list = list(st.get("pending_human") or [])
            open_hit_keys = {(h.get("party_id"), h.get("check")) for h in hits_list}
            for sp in parties_to_screen:
                if sp.get("dismissed") or not sp.get("name_resolved"):
                    continue
                scoped = dict(checklist)
                decisions = dt1.resolve({**st, **delta}, load_policy(), as_at)["items"]
                for key, check in (("checks", "sanctions"), ("media", "adverse_media")):
                    if decisions.get(f"{sp['party_id']}/{check}", {}).get("decision") == "REUSE":
                        scoped[key] = "N/A"
                new_chks, new_hits = ch.run_automated_screening_for_party(
                    sp, scoped, adapters.lookup, who, as_at
                )
                if new_chks:
                    checks_list.extend(new_chks)
                    auto_screened_ids.append(sp["party_id"])
                for nh in new_hits:
                    hk = (nh["party_id"], nh["check"])
                    if hk not in open_hit_keys:
                        open_hit_keys.add(hk)
                        hits_list.append(nh)
                    item = f"hit disposition: {P.label(sp)}/{nh['check']}"
                    if item not in pending_list:
                        pending_list.append(item)
            delta["checks"] = checks_list
            delta["hits_open"] = hits_list
            delta["pending_human"] = pending_list
            if auto_screened_ids:
                disc[i]["auto_screened"] = auto_screened_ids

        label = f"registry discrepancy resolved: {disc[i]['field']}"
        if auto_screened_ids:
            label += f" (auto-screened {', '.join(auto_screened_ids)})"
        await self._decide(sid, user, role, delta, label)
        msg = "discrepancy resolved"
        if auto_screened_ids:
            msg += f"; UK Sanctions and Adverse Media checks completed for {', '.join(auto_screened_ids)}"
        return True, msg

    async def _resolve_duplicate_party(self, sid, user, role, st, f):
        """Case owner: two same-name parties are different people ('distinct'), or one ('merge')."""
        reason, outcome = (f.get("reason") or "").strip(), f.get("outcome")
        if outcome not in ("distinct", "merge") or not reason:
            return False, "choose distinct or merge, and give a reason (party identity)"
        dups = [dict(d) for d in st.get("possible_duplicates") or []]
        i = int(f["idx"])
        if dups[i].get("resolved_by"):
            return False, "this possible duplicate is already resolved"
        who = actor(user, role)
        a, b = dups[i]["party_ids"]
        delta = {}
        if outcome == "merge":
            delta, problem = P.merge(st, a, b)
            if problem:
                return False, problem
            keep, drop = sorted((a, b), key=lambda x: int(x.split("-")[1]))
            for d in dups:                         # other flags naming the merged party now name the kept one
                d["party_ids"] = [keep if x == drop else x for x in d["party_ids"]]
                if d is not dups[i] and not d.get("resolved_by") and d["party_ids"][0] == d["party_ids"][1]:
                    d.update(resolved_by=who, outcome="merge", reason=f"same party after merging {drop} into {keep}")
        dups[i].update(resolved_by=who, outcome=outcome, reason=reason)
        delta["possible_duplicates"] = dups
        await self._decide(sid, user, role, delta, f"possible duplicate {a}/{b} ({dups[i]['name']}): {outcome}")
        return True, "parties merged" if outcome == "merge" else "confirmed as different people"

    # ---------- narrative ----------
    async def _review_section(self, sid, user, role, st, f):
        name, decision = f["section"], f.get("decision")
        secs = dict(st.get("sections") or {})
        sec = dict(secs[name])
        who = actor(user, role)
        if decision == "accept":
            secs[name] = {**sec, "reviewed": True, "reviewed_by": who}
        elif decision == "amend":
            text = (f.get("text") or "").strip()
            from cpa_agents.rules.language import find_decision_language
            if not text:
                return False, "amended text is empty"
            if find_decision_language(text):
                return False, "the amended text states or implies a credit decision (BR-D12)"
            secs[name] = {**sec, "text": text, "label": "human", "author": who, "reviewed": True, "reviewed_by": who}
        elif decision == "reject":
            reason = (f.get("reason") or "").strip()
            if not reason:
                return False, "give a reason for rejecting the section, so it can be redrafted"
            secs.pop(name)
        else:
            return False, "choose accept, amend or reject"
        delta = {"sections": secs}
        if decision == "reject":
            delta["rejected_sections"] = (st.get("rejected_sections") or []) + [{"section": name, "by": who,
                                                                                 "text": sec.get("text"),
                                                                                 "reason": reason}]
        await self._decide(sid, user, role, delta,
                           f"section {name}: {decision}" + (f" ({reason})" if decision == "reject" else ""))
        return True, {"accept": "section accepted", "amend": "section amended and accepted",
                      "reject": "section rejected - redraft needed"}[decision]

    # ---------- pricing, exceptions, submission ----------
    async def _authorise_pricing(self, sid, user, role, st, f):
        if not st.get("lending_request"):
            return False, "no lending request recorded yet"
        await self._decide(sid, user, role, {"pricing_authorised_by": actor(user, role),
                                             "pricing_authorisation": {"by": actor(user, role), "values": st["lending_request"],
                                                                       "date": date.today().isoformat()},
                                             "pending_human": [p for p in st.get("pending_human") or []
                                                               if p != "pricing/terms authorisation"]},
                           "pricing and terms authorised")
        return True, "pricing authorised"

    async def _authorise_exception(self, sid, user, role, st, f):
        if not ((f.get("rule") or "").strip() and (f.get("item") or "").strip() and (f.get("reason") or "").strip()):
            return False, "rule, item and reason are required (BR-E04)"
        exc = {"rule": f["rule"].strip(), "item": f["item"].strip(), "reason": f["reason"].strip(),
               "approved_by": actor(user, role), "date": date.today().isoformat()}
        await self._decide(sid, user, role, {"exceptions": (st.get("exceptions") or []) + [exc]},
                           f"authorised exception {exc['rule']} {exc['item']}")
        return True, "exception recorded"

    async def _confirm_terms(self, sid, user, role, st, f):
        assessment = dt1.resolve(st, load_policy(), date.today().isoformat())
        decision = assessment["activities"].get("request", {})
        reason = str(f.get("reason") or "").strip()
        if (not reason or not st.get("owner") or st.get("submitted") or decision.get("decision") != "CONFIRM"
                or prereq_hash(decision) != f.get("_prereq")):
            return False, "Review the current approved terms and provide a reason"
        source = assessment["source"]
        confirmation = dict(reason=reason, by=actor(user, role), date=date.today().isoformat(),
                            terms=source["terms"], source=source["case_id"], token=decision["token"])
        await self._decide(sid, user, role, {"terms_confirmation": confirmation,
                                            "submission_authorised_by": None}, "Owner confirmed unchanged terms")
        return True, "Unchanged terms confirmed"

    async def _authorise_submission(self, sid, user, role, st, f):
        g = evaluate(st, load_policy(), date.today().isoformat())
        if not g["submission_may_be_authorised"]:
            return False, "the gate does not allow submission yet: " + "; ".join(x["reason"] for x in g["gaps"][:3])
        await self._decide(sid, user, role, {"submission_authorised_by": actor(user, role),
                                             "authorised_decisions": dt1.fingerprint(g["applicability"]),
                                             "pending_human": [p for p in st.get("pending_human") or []
                                                               if p != "submission authorisation"]},
                           "submission to Credit authorised")
        return True, "submission authorised - run the submission step"

    # ---------- financial reconciliation (REQ-044) ----------
    async def _explain_difference(self, sid, user, role, st, f):
        text = (f.get("explanation") or "").strip()
        if len(text) < 10:
            return False, "an explanation of at least 10 characters is required (REQ-044)"
        item = next(i for i in reconcile.run(st, load_policy()) if i["key"] == f["key"])
        expl = [e for e in st.get("difference_explanations") or [] if e["key"] != f["key"]]
        expl.append({"key": f["key"], "kind": item["kind"], "description": item["description"], "values": item["values"],
                     "explanation": text, "by": actor(user, role), "date": date.today().isoformat()})
        await self._decide(sid, user, role, {"difference_explanations": expl},
                           f"financial difference explained: {item['description'][:120]}")
        return True, "explanation recorded"

    # ---------- notes ----------
    async def _add_note(self, sid, user, role, st, f):
        if not (f.get("text") or "").strip():
            return False, "note text is required"
        note = {"text": f["text"].strip(), "author": actor(user, role), "date": f.get("date") or date.today().isoformat(),
                "participants": [p.strip() for p in (f.get("participants") or "").split(",") if p.strip()]}
        await self._decide(sid, user, role, {"notes": (st.get("notes") or []) + [note]}, "note added (REQ-017)")
        return True, "note added"

    # ---------- Credit ----------
    async def _raise_query(self, sid, user, role, st, f):
        if not st.get("submitted"):
            return False, "the pack has not been submitted"
        if not (f.get("text") or "").strip():
            return False, "query text is required"
        qid = await raise_credit_query(self.sessions, APP, USER, sid, actor(user, role), f["text"].strip(),
                                       owner=st.get("owner"))
        return True, f"query {qid} raised"

    async def _resolve_query(self, sid, user, role, st, f):
        if not (f.get("resolution") or "").strip():
            return False, "a resolution is required"
        out = await resolve_credit_query(self.sessions, APP, USER, sid, actor(user, role), int(f["query_id"]),
                                         f["resolution"].strip(), pack_changed=f.get("pack_changed") == "on")
        pv = out["pack_version"]
        return True, "query resolved" + (f" - pack version {pv['version']} created" if pv else "")

    async def _record_outcome(self, sid, user, role, st, f):
        if f.get("outcome") not in ("approved", "approved with conditions", "declined", "referred"):
            return False, "choose an outcome"
        if not st.get("submitted"):
            return False, "the pack has not been submitted"
        conds = [c.strip() for c in (f.get("conditions") or "").splitlines() if c.strip()]
        if f["outcome"] == "approved with conditions" and not conds:
            return False, "list the conditions of approval"
        await self._decide(sid, user, role, {"credit_outcome": f["outcome"], "conditions": conds,
                                             "approved_submission": st["submitted"],
                                             "handoffs": [], "conditions_status": [], "approved_terms": None,
                                             "credit_decision_reference": f.get("reference") or "",
                                             "outcome_recorded_by": actor(user, role),
                                             "outcome_date": date.today().isoformat()},
                           f"Credit outcome: {f['outcome']}")
        return True, "outcome recorded"

    async def _update_handoff(self, sid, user, role, st, f):
        if f.get("kind") == "condition":
            conds = list(st.get("conditions_status") or [])
            i = int(f["idx"])
            if not (f.get("evidence") or "").strip():
                return False, "evidence is required to satisfy a condition (BR-P08)"
            conds[i] = {**conds[i], "status": "satisfied", "evidence": f["evidence"].strip(), "by": actor(user, role)}
            await self._decide(sid, user, role, {"conditions_status": conds}, f"condition satisfied: {conds[i]['condition']}")
            return True, "condition satisfied"
        hs = list(st.get("handoffs") or [])
        i = int(f["idx"])
        status = f.get("status")
        if status not in ("open", "in progress", "complete", "closed"):
            return False, "choose a status"
        if status == "closed" and not (f.get("reason") or "").strip():
            return False, "closing without completion needs a reason (BR-P10)"
        hs[i] = {**hs[i], "status": status, "owner": f.get("owner") or hs[i].get("owner") or actor(user, role),
                 "reason": (f.get("reason") or "").strip() or hs[i].get("reason")}
        await self._decide(sid, user, role, {"handoffs": hs}, f"handoff {hs[i]['task']}: {status}")
        return True, "handoff updated"

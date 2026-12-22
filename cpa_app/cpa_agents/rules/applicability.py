"""DT-1 decisions derived from current facts and one immutable approved version."""
from datetime import date
from hashlib import sha256
import json

from . import checks
from .parties import party_list
from .registry import norm_name, norm_ym

DIRECTOR = "director or shareholder change"
REVIEW = "periodic dealer credit review"
TERMS = ("facility_type", "amount", "terms", "pricing")


def fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def lifecycle(state):
    outcome = state.get("credit_outcome")
    if outcome not in ("approved", "approved with conditions"):
        return outcome or "with Credit"
    handoffs = state.get("handoffs") or []
    if not handoffs:
        return "awaiting handoffs"
    conditions = state.get("conditions") or []
    rows = state.get("conditions_status") or []
    if ((outcome == "approved with conditions" and not conditions)
            or [r.get("condition") for r in rows] != conditions
            or any(r.get("status") != "satisfied" or not str(r.get("evidence") or "").strip() for r in rows)):
        return "conditions outstanding"
    if any(h.get("status") not in ("open", "in progress", "in_progress", "complete", "closed")
           or (h.get("status") == "closed" and not str(h.get("reason") or "").strip()) for h in handoffs):
        return "handoff review"
    if any(h.get("approved_terms") != state.get("approved_terms") for h in handoffs):
        return "terms mismatch"
    if all(h.get("status") == "complete" or (h.get("status") == "closed" and h.get("reason")) for h in handoffs):
        return "completed"
    return "post-approval"


def verified(record, number):
    return bool(number and (record.get("entity") or record).get("registered_number") == number and record.get("status") == "active"
                and record.get("provider") and record.get("retrieved") and not record.get("has_insolvency_history"))


def approved_source(state, store, today):
    number = state.get("registered_number")
    if not verified(state.get("registry_record") or {}, number) or state.get("entity_name_resolved") is False:
        return None
    if any(d.get("field") in ("name", "registered_number") and not d.get("resolved_by")
           for d in state.get("registry_discrepancies") or []):
        return None
    return historical_source(state, store, today)


def historical_source(state, store, today):
    """Candidate only. The current case must independently pass comparison before use."""
    number = state.get("registered_number")
    if not number:
        return None
    candidates = []
    for case in store.cases_for_dealer(number, None):
        if case["case_id"] == state.get("case_id"):
            continue
        old = (store.get_snapshot(case["session_id"]) or {}).get("state") or {}
        receipt = old.get("submitted") or {}
        if (lifecycle(old) not in ("post-approval", "completed") or not old.get("outcome_recorded_by")
                or not receipt or receipt != old.get("approved_submission")
                or old.get("case_id") != case["case_id"] or old.get("hits_open") or old.get("case_halted")):
            continue
        try:
            if not date.fromisoformat(receipt["date"]) <= date.fromisoformat(old["outcome_date"]) <= date.fromisoformat(today):
                continue
        except (ValueError, KeyError, TypeError):
            continue
        candidates.append((old["outcome_date"], case["case_seq"], old))
    if not candidates:
        return None
    _, _, old = max(candidates)
    receipt = old["submitted"]
    pack = store.submitted_pack(old["case_id"], receipt)
    if (not pack or "parties" not in pack or not receipt.get("policy_version")
            or not verified(pack.get("registry_record") or {}, number)):
        return None
    header = pack["header"]
    if header["registered_number"] != number or header["case_id"] != old["case_id"]:
        return None
    loan = pack.get("lending_request") or (pack.get("terms_confirmation") or {}).get("terms") or {}
    terms = {k: loan.get(k) for k in TERMS}
    if terms != old.get("approved_terms"):
        return None
    return dict(case_id=old["case_id"], version=receipt["pack_version"], sha256=receipt["sha256"],
                approved=old["outcome_date"], policy=receipt.get("policy_version"), pack=pack, terms=terms)


def validity(value, cls, policy, today):
    days = policy.get("validity_days." + cls)
    if type(days) is not int or days < 0:
        return "validity unconfigured"
    try:
        age = (date.fromisoformat(today) - date.fromisoformat(value)).days
    except (TypeError, ValueError):
        return "missing or invalid date"
    return "future date" if age < 0 else "expired" if age > days else "current"


def identity(p):
    return p.get("ch_officer_id" if p.get("individual") else "company_number")


def same_party(p, other):
    return (identity(p) and identity(p) == identity(other)
            and p.get("individual") == other.get("individual")
            and p.get("name_resolved") is not False and other.get("name_resolved") is not False
            and norm_name(p["name"]) == norm_name(other["name"])
            and (not p.get("individual") or (norm_ym(p.get("dob")) and norm_ym(p.get("dob")) == norm_ym(other.get("dob"))))
            and sorted(p.get("roles", [])) == sorted(other.get("roles", []))
            and all(p.get(k) == other.get(k) for k in ("address", "nationality", "pct", "ownership_pct")))


def exposure(facilities):
    return sorted((str(f.get("lending_line")), str(f.get("limit")), str(f.get("drawn")))
                  for f in facilities or [])


def decisions(state, policy, today, source=None):
    markers = state.get("checklist") or {}
    types = set(state.get("case_types") or [])
    pack = source["pack"] if source else {}
    current = [p for p in party_list(state) if not p.get("dismissed")]
    prior = [p for p in party_list({**pack["header"], "parties": pack["parties"]}) if not p.get("dismissed")] if pack else []
    matches = {}
    duplicates = any(not d.get("resolved_by") for d in state.get("possible_duplicates") or [])
    unresolved = [d for d in state.get("registry_discrepancies") or [] if not d.get("resolved_by")]
    affected = {d.get("party_id") for d in unresolved}
    open_hits = bool(state.get("hits_open"))
    if not duplicates and not state.get("case_halted"):
        for p in current:
            if p["party_id"] in affected or (unresolved and not state.get("registry_decision")):
                continue
            rows = [q for q in prior if identity(p) == identity(q)]
            if (len(rows) == 1 and sum(identity(q) == identity(p) for q in current) == 1
                    and same_party(p, rows[0])):
                matches[p["party_id"]] = rows[0]["party_id"]
    unchanged = not unresolved and len(matches) == len(current) == len(prior)
    result = {"source": {k: v for k, v in source.items() if k != "pack"} if source else None,
              "policy": policy.version, "items": {}, "activities": {}}
    activities = result["activities"]
    for key, marker in markers.items():
        activities[key] = dict(marker=marker, decision="NOT_APPLICABLE" if marker == "N/A" else "PERFORM",
                               reason={"N/A": "outside DT-1 scope", "R": "required"}.get(
                                   marker, "fresh evidence needed" if source else "no eligible approved history"))
    register = checks.mandatory_register(markers, checks.parties_from_state(state))
    for line in register:
        pid, kind = line["party_id"], line["check"]
        row = result["items"][line["item"]] = dict(marker=line["marker"], decision="PERFORM", reason="required")
        # DT-1 footnote for director changes scopes R to changed persons. Other R types win.
        if line["marker"] == "R" and not (types == {DIRECTOR} and kind != "cra"):
            continue
        if not source:
            row["reason"] = "no eligible approved history"
            continue
        row["reason"] = "new, changed or unresolved identity"
        if kind == "cra":
            if state.get("cra_recorded_by"):
                row["reason"] = "current case assessment takes precedence"
                continue
            if open_hits:
                row["reason"] = "paused: open screening hit must be dispositioned"
                continue
            if not unchanged:
                continue
            rec = pack.get("cra") or {}
            valid = pack.get("cra_recorded_by") and rec.get("basis") and rec.get("outcome") in ("low", "medium")
        else:
            # A failed automatic attempt is not a check. Look through all attempts
            # so a later placeholder cannot hide a manual result, hit or failure.
            if any(h.get("party_id") == pid and h.get("check") == kind
                   for h in state.get("hits_open") or []):
                row["reason"] = "open screening hit must be dispositioned"
                continue
            if any(r.get("party_id") == pid and r.get("check") == kind
                   and (r.get("result") != "unavailable" or r.get("manual"))
                   for r in state.get("checks") or []):
                row["reason"] = "current case result takes precedence"
                continue
            if pid not in matches:
                continue
            rec = checks.latest(pack["checks"], matches[pid], kind) or {}
            valid = (rec.get("result") == "clear" and rec.get("performed_by") and rec.get("evidence_ref")
                     and rec.get("tool_used") and not (rec.get("manual") and checks.validate_manual(rec)))
        reason = validity(rec.get("date"), checks.CHECK_VALIDITY_CLASS.get(kind, kind), policy, today)
        if not valid:
            reason = "no clear evidenced result"
        elif reason == "current" and rec["date"] > source["approved"]:
            reason = "result postdates approval"
        row.update(reason=reason, date=rec.get("date"), decision="REUSE" if reason == "current" else "REFRESH")
        if reason == "current":
            row.update(source_party=matches.get(pid, pid), evidence=rec.get("evidence_ref") or rec.get("basis"),
                       performer=rec.get("performed_by") or pack.get("cra_recorded_by"),
                       tool_used=rec.get("tool_used"), list_version=rec.get("list_version"))
    for key, kinds in (("checks", ("kyc", "aml", "idv", "sanctions")), ("media", ("adverse_media",)), ("cra", ("cra",))):
        rows = [result["items"][line["item"]] for line in register if line["check"] in kinds]
        reused = sum(r["decision"] == "REUSE" for r in rows)
        if reused:
            activities[key].update(decision="REUSE" if reused == len(rows) else "PARTIAL_REFRESH",
                                   reason=f"{reused} of {len(rows)} covered")
        elif any(r["decision"] == "REFRESH" for r in rows):
            activities[key].update(decision="REFRESH", reason="prior evidence insufficient")
    if source:
        have = {i.get("info_class") for i in state.get("info_items") or []}
        for key, classes, eligible in (("entity", {"entity"}, "P-0" in matches),
                                       ("parties", {"director", "shareholder"}, unchanged),
                                       ("financial", {"financial"}, not open_hits and bool(pack.get("measures")) and not state.get("financial_statements"))):
            # Current declarations drive comparison. Their presence does not replace
            # the verification of those declarations against approved registry evidence.
            if key == "financial" and markers.get(key) == "C" and open_hits:
                activities[key]["reason"] = "paused: open screening hit must be dispositioned"
                continue
            if markers.get(key) != "C" or not eligible or (key == "financial" and classes & have):
                continue
            items = [i for i in pack["information"] if i.get("info_class") in classes]
            cls = {"financial": "financial_statements", "entity": "entity_verification",
                   "parties": "party_verification"}[key]
            if key != "financial" and not (state.get("registry_decision") or {}).get("source"):
                continue
            dates = [i.get("as_at") for i in items] if key == "financial" else [pack["registry_record"]["retrieved"]]
            if (classes == {i["info_class"] for i in items} and all(i.get("source") and i.get("confidence") != "low" for i in items)
                    and all(validity(dt, cls, policy, today) == "current" for dt in dates)):
                activities[key].update(decision="REUSE", reason="current approved evidence", date=min(dates))
                if key == "financial":
                    activities[key]["measures"] = pack["measures"]
        terms = source["terms"]
        if markers.get("request") == "C" and open_hits:
            activities["request"]["reason"] = "paused: open screening hit must be dispositioned"
        elif ("P-0" in matches and markers.get("request") == "C" and types and types <= {DIRECTOR, REVIEW}
                and not state.get("lending_request") and all(v and v != "not supplied" for v in terms.values())
                and (pack.get("pricing_authorised_by") or pack.get("terms_confirmation"))
                and (not state.get("facilities") or exposure(state["facilities"]) == exposure(pack.get("facilities")))):
            token = fingerprint([result["source"], state.get("request_text"), state.get("facilities"), state.get("owner"),
                                 state.get("documents"), state.get("case_types"), state.get("case_id")])
            confirmation = state.get("terms_confirmation") or {}
            confirmed = (confirmation.get("token") == token and confirmation.get("terms") == terms
                         and confirmation.get("reason") and confirmation.get("by"))
            activities["request"].update(decision="CONFIRMED" if confirmed else "CONFIRM", token=token,
                                         reason="owner confirmed unchanged terms" if confirmed else "owner review needed")
    return result


def resolve(state, policy, today):
    from ..store import get_store
    source = None
    if state.get("dt1_version") and state.get("case_id") and state.get("registry_record"):
        source = approved_source(state, get_store(), today)
    from .registry_reuse import invalid_reason
    problem = invalid_reason(state, source, policy, today)
    result = decisions(state, policy, today, None if problem else source)
    if problem and source:
        held_reason = (
            "paused: open screening hit must be dispositioned"
            if state.get("hits_open")
            else f"paused: {problem}"
        )
        result["held_source"] = source["case_id"]
        for row in result["activities"].values():
            if row.get("reason") == "no eligible approved history":
                row["reason"] = held_reason
        for row in result["items"].values():
            if row.get("reason") == "no eligible approved history":
                row["reason"] = held_reason
    if state.get("registry_decision"):
        result["registry"] = {**state["registry_decision"], "invalid": problem}
    return result


def effective(state, assessment):
    markers = dict(state.get("checklist") or {})
    if state.get("dt1_version") and state.get("case_id"):
        for key in ("entity", "parties", "financial"):
            if markers.get(key) == "C":
                markers[key] = "N/A" if assessment["activities"][key]["decision"] == "REUSE" else "R"
    return markers


def register_status(state, policy, today, assessment):
    reg = checks.mandatory_register(state["checklist"], checks.parties_from_state(state))
    # Keep attempts in the case, but do not display their dates/evidence as the reused result.
    records = [r for r in state.get("checks") or []
               if not (r.get("result") == "unavailable" and not r.get("manual")
                       and assessment["items"].get(f"{r.get('party_id')}/{r.get('check')}", {}).get("decision") == "REUSE")]
    status = checks.register_status(reg, records, state.get("hits_open") or [], today, policy,
                                    bool(state.get("cra_recorded_by")))
    src_case = (assessment.get("source") or {}).get("case_id")
    for line in status:
        row = assessment["items"][line["item"]]
        if row["decision"] == "REUSE" and line["status"] == "outstanding":
            line.update(
                status="complete",
                reason=f"Reused from {src_case}" if src_case else "Reused from prior approved case",
                reused=True,
                date=row["date"],
                check_date=row["date"],
                evidence_ref=row["evidence"],
                tool_used=row.get("tool_used"),
                list_version=row.get("list_version"),
            )
        elif line["check"] == "cra" and state.get("cra_recorded_by") and policy.is_set("validity_days.cra"):
            reason = validity((state.get("cra") or {}).get("date"), "cra", policy, today)
            if reason != "current":
                line.update(status="reperform", reason=reason)
    return status

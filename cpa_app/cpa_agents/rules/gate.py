"""DT-2 pack completeness gate (REQ-061, BR-P04): rules R1..R8 evaluated top to bottom. Every
BLOCK rule that applies is reported (so the owner sees all gaps at once); the result is the first
BLOCK rule in order, else ADVISORY (R7), else PASS (R8). Each gap carries rule, reason and the
corrective action (BR-U04). CALC-011 gives the completeness score."""
import re
from datetime import date

from . import checks as ch
from . import reconcile, applicability as dt1
from .calculations import pack_completeness
from .language import find_decision_language
from .policy import NOT_CONFIGURED, Policy
from .validity import assess

# Information classes needed per DT-1 activity (REQ-008..013)
INFO_FOR_ACTIVITY = {"entity": {"entity"}, "parties": {"director", "shareholder"},
                     "financial": {"financial"}, "security": {"security"}}
ALWAYS_INFO = {"consent", "data_protection"}

# Narrative sections (REQ-047..051). ESG is required only where the template requires it (BR-D08, OQ-08).
CORE_SECTIONS = ("business_background", "management_assessment", "conduct_performance")
SECURITY_SECTION = "security_review"
OPTIONAL_SECTIONS = ("esg",)

INFO_VALIDITY_CLASS = {"financial": "financial_statements"}

_INFO_LABELS = {
    "consent": "Consent to credit searches",
    "data_protection": "Data protection acknowledgement",
    "entity": "Company entity details",
    "director": "Director details",
    "shareholder": "Shareholder / beneficial owner details",
    "financial": "Financial statements",
    "security": "Security / collateral valuation details",
}
_INFO_ACTIONS = {
    "consent": "Case Owner to upload signed consent and record it in Documents (REQ-012)",
    "data_protection": "Case Owner to capture data protection acknowledgement with source in Documents (REQ-015)",
    "entity": "Case Owner to provide legal entity details with source in Documents (REQ-015)",
    "director": "Case Owner to provide active director details with source in Documents (REQ-015)",
    "shareholder": "Case Owner to provide shareholder / PSC details with source in Documents (REQ-015)",
    "financial": "Case Owner to upload latest financial accounts in Documents (REQ-015)",
    "security": "Case Owner to upload security valuation details in Documents (REQ-015)",
}
_CHECK_LABELS = {
    "kyc": "KYC",
    "aml": "AML",
    "idv": "ID verification",
    "sanctions": "UK Sanctions",
    "adverse_media": "Adverse media",
    "cra": "CRA",
    "fca": "FCA register",
}
_HIT_LABELS = {
    "potential_match": "possible match",
    "true_match": "confirmed match",
    "confirmed_match": "confirmed match",
}


def _check_label(chk: str | None) -> str:
    key = (chk or "").strip().lower()
    return _CHECK_LABELS.get(key, (chk or "Check").replace("_", " ").upper())


def _format_discrepancy_gap(d: dict) -> tuple[str, str]:
    field = (d.get("field") or "record").replace("_", " ")
    supplied = d.get("supplied")
    registry = d.get("registry")
    pid = d.get("party_id")
    pid_tag = f" ({pid})" if pid else ""
    issue = d.get("issue") or "mismatch"
    if supplied and registry and str(supplied).strip() != str(registry).strip():
        subject = f'{field} "{supplied}"{pid_tag} vs Companies House "{registry}"'
    elif supplied:
        subject = f'{field} "{supplied}"{pid_tag}'
    elif registry:
        subject = f'{field} "{registry}" (Companies House)'
    else:
        subject = field
    reason = f"Registry discrepancy unresolved for {subject} — {issue}"
    action = "Onboarding Analyst to resolve in Evidence (adopt Companies House record, enter manual evidence, or dismiss) (BR-D01)"
    return reason, action

# Figures checked for consistency between sections and the computed measures (R5). After a label,
# every plain number up to the end of the line (max 160 chars) is a candidate; thousands-formatted
# amounts (inputs such as 6,200,000) and identifiers (CALC-002) are not. A mismatch is reported only
# when no candidate equals the computed measure, so "current assets 6,200,000 / ... -> 1.55" passes.
_LABELS = {
    "gearing_x": r"gearing",
    "current_ratio": r"current ratio",
    "interest_cover_x": r"interest cover",
    "net_margin_pct": r"net (?:profit )?margin",
    "utilisation_pct": r"utilisation",
}
_PLAIN_NUMBER = re.compile(r"(?<![\w,.\-])(-?\d+(?:\.\d+)?)(?![\d,]|\.\d)")
_ISO_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")

RULE_ORDER = ("R1", "R2", "R3", "R4", "R5", "R6")


REGISTRY_MANUAL_ITEM = "registry/manual_verification"


def _gap(rule, reason, action, result="BLOCK", **extra):
    return {"rule": rule, "result": result, "reason": reason, "action": action, **extra}


def _required_info(checklist: dict) -> tuple[set, set]:
    req, cond = set(ALWAYS_INFO), set()
    for act, classes in INFO_FOR_ACTIVITY.items():
        if checklist.get(act) == "R":
            req |= classes
        elif checklist.get(act) == "C":
            cond |= classes
    return req, cond - req


def required_sections(checklist: dict) -> list[str]:
    return list(CORE_SECTIONS) + ([SECURITY_SECTION] if checklist.get("security") == "R" else [])


def _exception_for(state: dict, rule: str, item: str) -> dict | None:
    """BR-E04: an authorised exception names an approver and a reason."""
    for e in state.get("exceptions") or []:
        if e.get("rule") == rule and e.get("item") == item and e.get("approved_by") and e.get("reason"):
            return e
    return None


def _figures_in(text: str) -> dict[str, list[float]]:
    """label key -> candidate numbers stated after the label (see _LABELS)."""
    out: dict[str, list[float]] = {}
    for key, label in _LABELS.items():
        for m in re.finditer(label, text or "", re.IGNORECASE):
            window = _ISO_DATE.sub(" ", text[m.end():m.end() + 160].split("\n", 1)[0])
            cands = [float(n) for n in _PLAIN_NUMBER.findall(window)]
            if cands:
                out.setdefault(key, []).append(cands)
    return out


def figure_mismatches(text: str, measures: dict) -> list[tuple[str, float, float]]:
    """(key, stated, computed) where a labelled figure matches no candidate number."""
    out = []
    for key, mentions in _figures_in(text).items():
        m = measures.get(key)
        if not isinstance(m, (int, float)):
            continue
        for cands in mentions:
            if not any(abs(c - m) <= 0.005 for c in cands):
                out.append((key, cands[0], m))
    return out


_AMOUNT = re.compile(r"(?:£|GBP\s?)?(?<![\d,.])(\d{1,3}(?:,\d{3})+)(?:\.\d+)?(?![\d,])")


def known_amounts(state: dict) -> set[float]:
    """Every money figure the case can evidence: lending request, current limit and the change,
    facilities (drawn, limit, headroom), security value, measures and statement figures."""
    out: set[float] = set()
    lr = state.get("lending_request") or {}
    for v in (lr.get("amount"), lr.get("current_limit")):
        if isinstance(v, (int, float)):
            out.add(float(v))
    if isinstance(lr.get("amount"), (int, float)) and isinstance(lr.get("current_limit"), (int, float)):
        out.add(abs(float(lr["amount"]) - float(lr["current_limit"])))
    for f in state.get("facilities") or []:
        d, lm = f.get("drawn"), f.get("limit")
        out.update(float(x) for x in (d, lm) if isinstance(x, (int, float)))
        if isinstance(d, (int, float)) and isinstance(lm, (int, float)):
            out.add(float(lm - d))
    sec = state.get("security") or {}
    if isinstance(sec.get("value"), (int, float)):
        out.add(float(sec["value"]))
    for v in (state.get("measures") or {}).values():
        if isinstance(v, (int, float)):
            out.add(float(v))
    for s in (state.get("financial_statements") or []) + (state.get("financial_statement_versions") or []):
        out.update(float(v) for v in (s.get("figures") or {}).values() if isinstance(v, (int, float)))
    return out


def unsupported_amounts(text: str, state: dict) -> list[str]:
    """Money amounts (thousands-separated, optionally £/GBP) in the text that match no case figure
    (BR-D07: every statement traces to evidence). Identifiers such as registered numbers are not
    written with separators and are ignored."""
    known = known_amounts(state)
    out = []
    for m in _AMOUNT.finditer(text or ""):
        val = float(m.group(1).replace(",", ""))
        if not any(abs(val - k) <= 0.5 for k in known):
            out.append(m.group(1))
    return out


def evaluate(state: dict, policy: Policy, as_at: str | None = None) -> dict:
    as_at = as_at or date.today().isoformat()
    checklist = state.get("checklist") or {}
    gaps: list[dict] = []
    advisories: list[dict] = []
    done = total = 0

    if not checklist:
        gaps.append(_gap("R1", "no applicable requirement set (DT-1) for this case",
                         "run intake classification to build the checklist"))

    # ---- R1 mandatory section or field missing ----
    have = {i.get("info_class") for i in state.get("info_items") or []}
    assessment = dt1.resolve(state, policy, as_at)
    if state.get("reused_measures") and assessment["activities"].get("financial", {}).get("measures") != state.get("measures"):
        gaps.append(_gap("R1", "approved financial evidence changed", "refresh financial analysis"))
    registry = assessment.get("registry") or {}
    if registry.get("invalid"):
        gaps.append(_gap("R1", registry["invalid"], "refresh registry verification before submission"))
    if state.get("registration_resolution") and not state.get("registered_number"):
        gaps.append(_gap("R1", "company number unresolved", "obtain the company number and rerun intake", requirement="registration"))
    if registry.get("action") and not registry.get("compared") and (state.get("registry_record") or {}).get("entity"):
        gaps.append(_gap("R1", "registry comparison pending", "compare all submitted parties"))
    confirmed = assessment["activities"].get("request", {}).get("decision") == "CONFIRMED"
    req_info, cond_info = _required_info(dt1.effective(state, assessment))
    for cls in sorted(req_info):
        total += 1
        if cls in have:
            done += 1
        else:
            info_name = _INFO_LABELS.get(cls, cls.replace("_", " ").capitalize())
            info_action = _INFO_ACTIONS.get(cls, f"Case Owner to capture {cls.replace('_', ' ')} information with its source in Documents (REQ-015)")
            gaps.append(_gap("R1", f"{info_name} missing", info_action, info_class=cls))
    for cls in sorted(cond_info - have):
        advisories.append(_gap("R7", f"conditional information not captured: {cls}",
                               "confirm it is unchanged since the last case or refresh it", "ADVISORY"))
    sections = state.get("sections") or {}
    if checklist.get("security") == "N/A":
        sections = {k: v for k, v in sections.items() if k != SECURITY_SECTION}
    for s in required_sections(checklist) if checklist else []:
        total += 1
        if s in sections and (sections[s].get("text") or "").strip():
            done += 1
        else:
            gaps.append(_gap("R1", f"mandatory template section missing: {s}",
                             f"draft the {s.replace('_', ' ')} section and have the owner accept it", section=s))
    for s in OPTIONAL_SECTIONS:
        if s not in sections:
            advisories.append(_gap("R7", f"optional section empty: {s}",
                                   "complete if the template requires it (BR-D08, OQ-08)", "ADVISORY"))
    for key, what, action in (("lending_request", "lending request", "record the lending request (REQ-055)"),
                              ("pricing_authorised_by", "pricing and terms authorisation",
                               "obtain authorisation from the pricing authority (REQ-058)")):
        total += 1
        if confirmed or state.get(key):
            done += 1
        else:
            gaps.append(_gap("R1", f"{what} missing", action, requirement=key))
    # credit reference result (REQ-081): required only where policy says so; unset is a config gap
    cr = state.get("credit_reference") or {}
    cr_required = policy.get("credit_reference_required")
    if cr_required is True:
        total += 1
        if cr:
            done += 1
        else:
            gaps.append(_gap("R1", "credit reference result missing",
                             "run the bureau search (consent to searches must be on file, REQ-012), or record "
                             "a manual alternative with evidence (REQ-092)", requirement="credit_reference"))
    elif cr_required is NOT_CONFIGURED and not cr:
        advisories.append(_gap("R7", "no credit reference result on file; whether one is required is NOT CONFIGURED",
                               "policy owner to set credit_reference_required in policy.yaml", "ADVISORY"))
    lr = state.get("lending_request") or {}
    pa = state.get("pricing_authorised_by")
    if pa and lr.get("preparer") and str(pa).strip().lower() == str(lr["preparer"]).strip().lower():
        gaps.append(_gap("R1", "pricing authorised by its preparer (BR-E02)",
                         "obtain authorisation from a different authorised role", requirement="pricing_authorised_by"))

    # ---- R2 mandatory check outstanding ----
    status = dt1.register_status(state, policy, as_at, assessment) if checklist else []
    for line in status:
        total += 1
        if line["status"] == "complete":
            done += 1
        elif line["status"] in ("outstanding", "open", "reperform"):
            item = line["item"]                      # "<party_id>/<check>": exceptions are per party ID
            chk_name = _check_label(line.get("check"))
            party_name = line.get("party") or "case"
            party_id = line.get("party_id")
            who = f"{party_name} ({party_id})" if party_id and party_id != party_name else party_name
            exc = _exception_for(state, "R2", item)
            if exc:
                done += 1
                advisories.append(_gap("R2", f"{item} open under authorised exception", "none",
                                       "ADVISORY", exception=exc))
            else:
                raw_reason = (line.get("reason") or "").strip()
                if line.get("check") == "cra":
                    reason = "Customer Risk Assessment (CRA) outcome not recorded for this dealer relationship (BR-D03)"
                    action = "Onboarding / Financial Crime Analyst to record Customer Risk Assessment in Checks"
                elif line.get("check") == "sanctions" and line.get("name_resolved") is False:
                    reason = f"UK Sanctions held for {who} — awaiting official name confirmation"
                    action = "Onboarding Analyst to resolve director name discrepancy in Evidence; screening runs automatically"
                elif line["status"] == "reperform":
                    reason = f"{chk_name} for {who} needs re-running: {raw_reason}" if raw_reason else f"{chk_name} for {who} needs re-running"
                    action = "Onboarding / Financial Crime Analyst to re-run check or record manual evidence in Checks (REQ-092)"
                else:
                    detail = raw_reason if raw_reason and who not in raw_reason else "awaiting verification with evidence"
                    reason = f"{chk_name} check outstanding for {who} — {detail}"
                    action = "Onboarding / Financial Crime Analyst to complete check or record manual evidence in Checks (REQ-092)"
                gaps.append(_gap("R2", reason, action, item=item))
    if checklist.get("checks") in ("R", "C") and not policy.is_set("fca_regulatory_scope"):
        advisories.append(_gap("R7", "FCA regulatory check scope NOT CONFIGURED (OQ-01)",
                               "SME to define the scope in policy.yaml before go-live", "ADVISORY"))

    # ---- R3 hit undispositioned ----
    for h in state.get("hits_open") or []:
        who = f"{h.get('party_name') or h.get('party')} ({h.get('party_id')})"
        chk_name = _check_label(h.get("check"))
        res_key = str(h.get("result") or "hit").strip().lower()
        res_label = _HIT_LABELS.get(res_key, res_key.replace("_", " "))
        gaps.append(_gap("R3", f"{chk_name} {res_label} awaiting disposition for {who}",
                         "Financial Crime Analyst to review hit evidence and record disposition in Checks (REQ-032)"))
    if ch.halted(state):
        confirmed = next(
            (h for h in (state.get("hits_open") or [])
             if str(h.get("result") or "").strip().lower() in ("true_match", "confirmed_match")),
            None,
        )
        if confirmed:
            c_who = f"{confirmed.get('party_name') or confirmed.get('party')} ({confirmed.get('party_id')})"
            c_chk = _check_label(confirmed.get("check"))
            halt_msg = f"Case halted: confirmed {c_chk} match for {c_who} escalated to Financial Crime Compliance"
        else:
            halt_msg = "Case halted: confirmed match escalated to Financial Crime Compliance"
        gaps.append(_gap("R3", halt_msg, "Financial Crime Analyst to coordinate Financial Crime Compliance outcome"))

    # ---- R4 narrative unreviewed (incl. decision language BR-D12 and uncited text ARCH-G08) ----
    for name, sec in sorted(sections.items()):
        if not sec.get("reviewed"):
            gaps.append(_gap("R4", f"narrative not accepted by the case owner: {name}",
                             "case owner to accept, amend or reject the section (REQ-052)", section=name))
        if find_decision_language(sec.get("text", "")):
            gaps.append(_gap("R4", f"decision language in {name} (BR-D12)",
                             "remove any statement or implication of a credit decision", section=name))
        if not sec.get("evidence") and sec.get("label") != "human":
            gaps.append(_gap("R4", f"uncited drafted text in {name} (ARCH-G08)",
                             "link each assertion to evidence, or have a named human author it", section=name))

    # ---- R5 numbers inconsistent between sections ----
    measures = state.get("measures") or {}
    for name, sec in sorted(sections.items()):
        for key, val, m in figure_mismatches(sec.get("text", ""), measures):
            gaps.append(_gap("R5", f"{name} states {key} {val}, analysis shows {m}",
                             "correct the section to the computed figure", section=name))
    for name, sec in sorted(sections.items()):
        for amt in unsupported_amounts(sec.get("text", ""), state):
            gaps.append(_gap("R5", f"{name} states amount {amt}, which matches no figure in the case "
                                   f"(lending request {float(lr.get('amount') or 0):,.0f})",
                             "correct the amount to the lending request or the evidenced figure", section=name))
    # numbers inconsistent between sources: tie-outs, versions, documents, unaudited basis (REQ-044)
    for it in reconcile.run(state, policy):
        if it["explained"]:
            advisories.append(_gap("R5", f"{it['description']} - explained by {it['explained'].get('by')}",
                                   "none", "ADVISORY", item=it["key"], explanation=it["explained"].get("explanation")))
        elif it["severity"] == "BLOCK":
            gaps.append(_gap("R5", it["description"], it["action"] + " (record the explanation in the workbench)",
                             item=it["key"]))
        else:
            advisories.append(_gap("R7", it["description"], it["action"], "ADVISORY", item=it["key"]))

    # ---- R6 information past validity ----
    for item in state.get("info_items") or []:
        vc = INFO_VALIDITY_CLASS.get(item.get("info_class"))
        if not vc:
            continue
        v = assess(vc, item.get("as_at"), as_at, policy)
        label = f"{item.get('info_class')} dated {item.get('as_at') or 'undated'}"
        if v["stale"]:
            exc = _exception_for(state, "R6", label)
            if exc:
                advisories.append(_gap("R6", f"{label} past validity under authorised exception", "none",
                                       "ADVISORY", exception=exc))
            else:
                gaps.append(_gap("R6", f"{label} past validity ({v['display']})",
                                 f"{v['action']}, or record an authorised exception (BR-E04)", item=label))
        elif v["stale"] is None:
            advisories.append(_gap("R7", f"cannot confirm {label} is current: validity NOT CONFIGURED (OQ-06)",
                                   "policy owner to set DT-5 validity periods", "ADVISORY"))
    reg = state.get("registry_record") or {}
    rv = state.get("registry_verification") or {}
    reg_unavailable = reg.get("status") == "unavailable"
    if reg:
        # registry unavailable: a manual verification stands in, aged from its own check date
        reg_date = rv.get("as_at") if reg_unavailable and rv else reg.get("retrieved")
        v = assess("registry_result", reg_date, as_at, policy)
        if v["stale"]:
            gaps.append(_gap("R6", f"registry record past validity ({v['display']})", v["action"]))
    if cr:
        # age from the bureau's own as-at date (when the data was true), not when we fetched it
        cr_date = cr.get("as_at") or cr.get("retrieved")
        v = assess("credit_reference_result", cr_date, as_at, policy)
        label = f"credit reference result dated {cr_date or 'undated'}"
        if v["stale"]:
            exc = _exception_for(state, "R6", label)
            if exc:
                advisories.append(_gap("R6", f"{label} past validity under authorised exception", "none",
                                       "ADVISORY", exception=exc))
            else:
                gaps.append(_gap("R6", f"{label} past validity ({v['display']})",
                                 f"{v['action']}, or record an authorised exception (BR-E04)", item=label, requirement="credit_reference"))
        elif v["stale"] is None:
            advisories.append(_gap("R7", f"cannot confirm {label} is current: validity NOT CONFIGURED (OQ-06)",
                                   "policy owner to set DT-5 validity periods", "ADVISORY"))
    for d in state.get("possible_duplicates") or []:
        if not d.get("resolved_by"):
            ids = d.get("party_ids") or []
            gaps.append(_gap("R1", f"possible duplicate party: {' and '.join(ids)} share the name {d.get('name')}",
                             "case owner to confirm they are different people, or merge them (party identity)",
                             item=d.get("id")))
    for d in state.get("registry_discrepancies") or []:
        if not d.get("resolved_by"):
            d_reason, d_action = _format_discrepancy_gap(d)
            gaps.append(_gap("R1", d_reason, d_action, requirement="discrepancy"))
    if reg_unavailable:
        if not rv:
            gaps.append(_gap("R1", "registry verification outstanding: the registry lookup was unavailable",
                             "Onboarding Analyst to record a manual registry verification with evidence (REQ-092)",
                             item=REGISTRY_MANUAL_ITEM))
        elif rv.get("outcome") == "differences found":
            label = "registry differences recorded by the Onboarding Analyst"
            exc = _exception_for(state, "R1", REGISTRY_MANUAL_ITEM)
            if exc:
                advisories.append(_gap("R1", f"{label}, under authorised exception", "none", "ADVISORY",
                                       item=REGISTRY_MANUAL_ITEM, exception=exc))
            else:
                gaps.append(_gap("R1", f"{label}: {rv.get('details') or 'see the verification'}",
                                 "resolve the differences with the dealer, or record an authorised exception (BR-E04)",
                                 item=REGISTRY_MANUAL_ITEM))

    completeness = pack_completeness(done, total)
    blocking = [g for g in gaps if g["result"] == "BLOCK"]
    if blocking or completeness.value is None or completeness.value < 100:
        first = min((RULE_ORDER.index(g["rule"]) for g in blocking), default=0)
        result, deciding = "BLOCK", RULE_ORDER[first]
    elif advisories:
        result, deciding = "ADVISORY", "R7"
    else:
        result, deciding = "PASS", "R8"
    return {"result": result, "deciding_rule": deciding,
            "submission_may_be_authorised": result in ("PASS", "ADVISORY"),
            "gaps": blocking, "advisories": advisories,
            "completeness": completeness.as_dict(), "mandatory_items": {"complete": done, "applicable": total},
            "applicability": assessment, "check_register": status, "policy_version": policy.version, "as_at": as_at}

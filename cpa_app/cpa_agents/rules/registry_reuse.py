"""Preflight for DT-1. Only the server selects and enriches from immutable evidence."""
from collections import Counter
from datetime import date, timedelta
import re

from . import applicability as dt
from .registry import norm_name, norm_ym

FIELDS = ("ch_officer_id", "company_number", "dob", "nationality", "address", "pct")
WINDOWS = ("entity_verification", "party_verification", "registry_result")


def legal_name(value):
    # Preserve legal form. The legacy name normaliser collapses PLC and LLP into Ltd.
    return re.sub(r"\blimited$", "ltd", " ".join(re.findall(r"\w+|&", (value or "").casefold())))


def resolve_number(name, address, store, today):
    if not legal_name(name) or not legal_name(address):
        return ""
    numbers = {n for label, n in store.registered_companies() if n and legal_name(label) == legal_name(name)}
    matched = []
    for number in numbers:
        src = dt.historical_source({"registered_number": number}, store, today)
        if src:
            entity = src["pack"]["registry_record"].get("entity") or {}
            if (legal_name(entity.get("name")) == legal_name(name)
                    and legal_name(entity.get("registered_address")) == legal_name(address)):
                matched.append(number)
    return matched[0] if len(matched) == 1 else ""


def risk(state, include_open_hits=True):
    return (state.get("case_halted") or (include_open_hits and state.get("hits_open"))
            or (state.get("cra") or {}).get("outcome") == "high"
            or (state.get("credit_reference") or {}).get("risk_band") == "adverse_public_notice")


def ineligible(state, src, policy, today):
    markers = state.get("checklist") or {}
    if markers.get("entity") != "C" or markers.get("parties") != "C":
        return "fresh verification required by DT-1"
    if not src:
        return "no eligible approval"
    pack = src["pack"]
    record = pack["registry_record"]
    entity = record.get("entity") or {}
    if not legal_name(entity.get("name")) or legal_name(entity["name"]) != legal_name(state.get("dealer_name")):
        return "legal name differs"
    if state.get("registered_address") and legal_name(state["registered_address"]) != legal_name(entity.get("registered_address")):
        return "registered address differs"
    if (risk(state, include_open_hits=False) or risk(pack) or record.get("accounts_overdue") or record.get("confirmation_statement_overdue")
            or any(not d.get("resolved_by") for d in state.get("possible_duplicates") or [])):
        return "risk or unresolved identity"
    for key in WINDOWS:
        reason = dt.validity(record.get("retrieved"), key, policy, today)
        if reason != "current":
            return f"{key}: {reason}"
    if record["retrieved"] > src["approved"]:
        return "registry date after approval"
    if not pack.get("parties") or not all(isinstance(record.get(k), list) for k in ("officers", "shareholders")):
        return "incomplete approved registry"
    return None


def roster(state):
    return [p for p in state.get("parties") or [] if not p.get("dismissed")]


def signature(state):
    return dt.fingerprint([{k: p.get(k) for k in ("party_id", "name", "roles", "individual", *FIELDS)}
                           for p in roster(state)])


def invalid_reason(state, src, policy, today):
    info = state.get("registry_decision") or {}
    if not info.get("source"):
        return None
    if not src or src["sha256"] != info.get("digest") or src["case_id"] != info["source"]:
        return "approved source changed"
    if info.get("roster") != signature(state):
        return "party information changed"
    return ineligible(state, src, policy, today)


def conflicts(row, old):
    for key in FIELDS:
        a, b = row.get(key), old.get(key)
        if a is None or a == "":
            continue
        if key == "dob":
            a, b = norm_ym(a), norm_ym(b)
        if a != b:
            return True
    return False


def preflight(state, store, policy, today):
    """Return the decision, a detached registry snapshot and enriched case-local parties."""
    markers = state.get("checklist") or {}
    source = (dt.historical_source(state, store, today)
              if markers.get("entity") == markers.get("parties") == "C" else None)
    rows = [dict(p) for p in state.get("parties") or []]
    current = roster({"parties": rows})
    changes = []
    def fresh(reason):
        return dict(action="FULL", reason=reason, differences=changes), None, None

    reason = ineligible(state, source, policy, today)
    if reason:
        return fresh(reason)
    old = roster(source["pack"])
    if any(not row.get("roles") for row in old + current):
        return fresh("missing party role")
    if not old or not current:
        return fresh("missing party list")
    seen = Counter(norm_name(p["name"]) for p in current)
    prior = Counter(norm_name(p["name"]) for p in old)
    touched, covered = set(), set()
    for row in current:
        name = norm_name(row["name"])
        given = {k: row[k] for k in ("name", "roles", *FIELDS) if row.get(k) is not None}
        diff = dict(party_id=row["party_id"], submitted=given, name=row["name"])
        changes.append(diff)
        if not name or seen[name] != 1 or prior[name] > 1:
            diff["result"] = "ambiguous"
            return fresh("ambiguous names")
        previous = next((p for p in old if norm_name(p["name"]) == name), None)
        if not previous:
            diff["result"] = "new or renamed"
            touched.update(row["roles"])
            continue
        covered.add(previous["party_id"])
        diff.update(previous=previous["name"], prior_roles=previous["roles"], previous_pct=previous.get("pct"))
        if (not dt.identity(previous) or previous.get("name_resolved") is False
                or previous.get("individual") != row.get("individual")
                or (previous.get("individual") and not previous.get("dob"))
                or sum(dt.identity(p) == dt.identity(previous) for p in old) != 1):
            return fresh("unverified or ambiguous prior identity")
        if conflicts(row, previous) or set(row["roles"]) != set(previous["roles"]):
            diff["result"] = "details or roles changed"
            touched.update([*row["roles"], *previous["roles"]])
            continue
        # The historical link provides candidate details, never a new check or a hit disposition.
        inherited = {k: previous[k] for k in FIELDS
                     if previous.get(k) is not None and row.get(k) in (None, "")}
        row.update(inherited)
        row["history_fields"] = sorted(inherited)
        diff.update(result="matched approved record", inherited=sorted(inherited))
    for p in old:
        if p["party_id"] not in covered:
            changes.append(dict(previous=p["name"], prior_roles=p["roles"], result="omitted, verify removal"))
            touched.update(p["roles"])
    record = source["pack"]["registry_record"]
    scopes = []
    if "director" in touched:
        scopes.append("officers")
    if touched.intersection({"shareholder", "ubo"}):
        scopes.append("shareholders")
    end = date.fromisoformat(record["retrieved"]) + timedelta(days=min(policy.get("validity_days."+k) for k in WINDOWS))
    decision = dict(action="TARGETED" if scopes else "REUSE", scopes=scopes, differences=changes,
                    source=source["case_id"], version=source["version"], digest=source["sha256"],
                    retrieved=record["retrieved"], valid_until=end.isoformat(),
                    reason="roster differences" if scopes else "matched approved company and roster")
    return decision, record, rows


def confirm_fresh_directors(state, parties, record, decision, store, today):
    """Use only fresh officer details. The approved identity is a cross-check after a full refresh."""
    number = state.get("registered_number")
    if (decision.get("action") != "FULL" or (state.get("checklist") or {}).get("entity") != "C"
            or not (decision.get("reason", "").endswith(": expired")
                    or set(state.get("case_types") or []) == {dt.DIRECTOR})
            or record.get("retrieved") != today or not dt.verified(record, number)
            or risk(state) or record.get("accounts_overdue") or record.get("confirmation_statement_overdue")
            or any(not d.get("resolved_by") for d in state.get("possible_duplicates") or [])):
        return
    src = dt.historical_source(state, store, today)
    if not src or risk(src["pack"]):
        return
    for reg in (record, src["pack"]["registry_record"]):
        company = reg.get("entity") or {}
        if (not company.get("name") or legal_name(company["name"]) != legal_name(state.get("dealer_name"))
                or (state.get("registered_address") and
                    legal_name(company.get("registered_address")) != legal_name(state["registered_address"]))):
            return
    active = roster(state)
    prior = roster(src["pack"])
    officers = [o for o in record.get("officers") or [] if isinstance(o, dict)
                and o.get("role") == "director" and not o.get("resigned_on")]
    for p in parties:
        if (p.get("roles") != ["director"] or not p.get("individual") or p.get("dob")
                or p.get("ch_officer_id") or p.get("dismissed") or p.get("source") == "Companies House"):
            continue
        name = norm_name(p["name"])
        groups = [[r for r in rows if norm_name(r.get("name")) == name] for rows in (active, prior, officers)]
        if not name or any(len(group) != 1 for group in groups):
            continue
        old, fresh = groups[1][0], groups[2][0]
        oid, dob = fresh.get("officer_id"), norm_ym(fresh.get("dob"))
        if (not oid or not re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", dob)
                or not old.get("individual") or old.get("roles") != ["director"]
                or old.get("name_resolved") is not True or old.get("ch_officer_id") != oid
                or norm_ym(old.get("dob")) != dob or conflicts(p, old)
                or old.get("nationality") != fresh.get("nationality")
                or sum(dt.identity(r) == oid for r in prior) != 1
                or sum(o.get("officer_id") == oid for o in officers) != 1):
            continue
        p["dob"] = dob
        p["registry_fields"] = ["dob", "ch_officer_id"]
        if fresh.get("nationality") and not p.get("nationality"):
            p["registry_fields"].append("nationality")
        decision.setdefault("fresh_confirmations", []).append(
            dict(party_id=p["party_id"], previous_party=old["party_id"], case_id=src["case_id"], digest=src["sha256"]))


def review_ownership(parties, registry, decision, result):
    """PSC data is not an exhaustive beneficial ownership register."""
    from .registry import compare_people
    issues = result["discrepancies"]
    owners = [p for p in parties if "ubo" in p["roles"]]
    for p in owners:
        _, links = compare_people("ubo", [p], registry.get("shareholders") or [])
        if p["party_id"] in links:
            result["links"].setdefault(p["party_id"], links[p["party_id"]])
        else:
            issues.append(dict(field="ubo", supplied=p["name"], party_id=p["party_id"],
                               issue="verify beneficial ownership with supporting documents"))
    if not owners and any("shareholder" in p["roles"] and not p["individual"] for p in parties):
        issues.append(dict(field="ubo", issue="corporate shareholder requires beneficial owner evidence"))
    for row in decision["differences"]:
        if row.get("result") == "omitted, verify removal" and not any(
                norm_name(d.get("registry")) == norm_name(row["previous"]) for d in issues):
            issues.append(dict(field="prior_party", supplied=row["previous"],
                               issue="confirm removal or provide the missing party details"))
    if issues:
        result["matches"] = False

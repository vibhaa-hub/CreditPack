"""Registry comparison (REQ-020/021, BR-D01) and ownership reconciliation (REQ-022, BR-D10).
Discrepancies are reported for the case owner to resolve; nothing here resolves them."""
import re
from decimal import Decimal
from difflib import SequenceMatcher

from .policy import NOT_CONFIGURED, Policy

_SUFFIX = re.compile(r"\b(limited|ltd|plc|llp)\.?$")


def norm_name(s: str) -> str:
    s = re.sub(r"[^\w\s&]", " ", (s or "").lower())
    s = re.sub(r"\s+", " ", s).strip()
    return _SUFFIX.sub("ltd", s).strip()


def norm_ym(dob: str | None) -> str:
    """Normalise YYYY-MM-DD, YYYY-MM, DD/MM/YYYY, or MM/YYYY to YYYY-MM for Companies House comparison."""
    s = (str(dob or "")).strip().split("T", 1)[0]
    if not s:
        return ""
    m = re.match(r"^(\d{4})-(\d{1,2})(?:-\d{1,2})?$", s)
    if m:
        yyyy, mm = int(m.group(1)), int(m.group(2))
        return f"{yyyy:04d}-{mm:02d}" if mm > 0 else ""
    m = re.match(r"^(?:\d{1,2}/)?(\d{1,2})/(\d{4})$", s)
    if m:
        mm, yyyy = int(m.group(1)), int(m.group(2))
        return f"{yyyy:04d}-{mm:02d}" if mm > 0 else ""
    return s[:7]


def compare_entity(supplied: dict, registry: dict) -> list[dict]:
    """Compare supplied entity fields with the registry record. Only fields present on both sides
    are compared; a field missing from the registry record is itself a discrepancy."""
    out = []
    for f in ("name", "registered_number", "registered_address", "legal_form"):
        a, b = supplied.get(f), registry.get(f)
        if a is None:
            continue
        if b is None:
            out.append({"field": f, "supplied": a, "registry": None, "issue": "not in registry record"})
        elif (norm_name(a) if f in ("name", "legal_form", "registered_address") else str(a).strip().upper()) != \
             (norm_name(b) if f in ("name", "legal_form", "registered_address") else str(b).strip().upper()):
            out.append({"field": f, "supplied": a, "registry": b, "issue": "differs"})
    return out


def _people(rows) -> list[dict]:
    """Registry people as dicts (a plain string is a name with no identifiers)."""
    return [{"name": r} if isinstance(r, str) else dict(r) for r in rows or []]


def _candidate_summary(o: dict, role: str) -> dict:
    out = {"name": o.get("name"), "role": o.get("role") or role}
    for k in ("officer_id", "psc_id", "dob", "nationality", "ownership_band"):
        if o.get(k):
            out[k] = o[k]
    return out


def _is_potential_name_match(p_name: str, o_name: str, *, same_dob: bool = False) -> bool:
    """True when `p_name` is a shortened (omitted middle name) or misspelled variant of `o_name`."""
    pn, on = norm_name(p_name), norm_name(o_name)
    if not pn or not on:
        return False
    if pn == on:
        return True
    pt = [t for t in pn.split() if len(t) >= 2]
    ot = [t for t in on.split() if len(t) >= 2]
    if len(pt) >= 2 and len(ot) >= 2:
        # Omitted middle name(s) ("Robert Forrester" vs "Robert Thomas Forrester")
        if (pt[0] == ot[0] and pt[-1] == ot[-1]) or set(pt) <= set(ot) or set(ot) <= set(pt):
            return True
        # Misspelled first & last name ("Robbert Forester" vs "Robert Thomas Forrester")
        first_sim = SequenceMatcher(None, pt[0], ot[0]).ratio()
        last_sim = SequenceMatcher(None, pt[-1], ot[-1]).ratio()
        if first_sim >= 0.80 and last_sim >= 0.80:
            return True
        if same_dob and (last_sim >= 0.78 or SequenceMatcher(None, pn, on).ratio() >= 0.72):
            return True
    return len(pt) >= 2 and len(ot) >= 2 and SequenceMatcher(None, pn, on).ratio() >= 0.80


def compare_people(role: str, supplied: list[dict], registry: list) -> tuple[list[dict], dict]:
    """Link supplied parties to registry officers/PSCs (party-identity spec). A confirmed link needs
    an equal officer/PSC ID, or an equal normalised name plus equal YYYY-MM date of birth. Shortened,
    misspelled, name-only, or ambiguous matches become discrepancies for an Onboarding Analyst.
    Returns `(discrepancies, links {party_id: officer_id})`."""
    reg = _people(registry)
    out, links, accounted = [], {}, set()

    def disc(issue, p=None, o=None, **kw):
        out.append({"field": role, "supplied": p and p["name"], "registry": o and o["name"], "issue": issue,
                    "party_id": p and p.get("party_id"), "officer_id": o and o.get("officer_id"), **kw})

    for p in supplied or []:
        if p.get("dismissed"):
            continue
        pid = p.get("party_id")
        # One person may have distinct officer and PSC identifiers. Link each role
        # independently using its unique name and DOB when carrying a prior dual role.
        inherited_dual = ("history_fields" in p and len(p.get("roles") or []) > 1 and p.get("dob")
                          and not any(o.get("officer_id") == p.get("ch_officer_id") for o in reg))
        if p.get("ch_officer_id") and not inherited_dual:
            o = next((o for o in reg if o.get("officer_id") and
                      str(o["officer_id"]).upper() == str(p["ch_officer_id"]).upper()), None)
            if o:
                if "history_fields" in p and (
                        norm_name(p["name"]) != norm_name(o.get("name"))
                        or (o.get("dob") and norm_ym(p.get("dob")) != norm_ym(o["dob"]))):
                    disc("registry identity differs from approved party", p, o)
                    accounted.add(id(o))
                    continue
                if pid:
                    links[pid] = o["officer_id"]
                accounted.add(id(o))
            else:
                disc("supplied officer ID not on registry", p)
            continue

        p_ym = norm_ym(p.get("dob"))
        namesakes = [o for o in reg if norm_name(o["name"]) == norm_name(p["name"])]
        if namesakes:
            if p_ym:
                exact = [o for o in namesakes if norm_ym(o.get("dob")) == p_ym]
                if len(exact) == 1 and exact[0].get("officer_id"):
                    if pid:
                        links[pid] = exact[0]["officer_id"]
                    accounted.add(id(exact[0]))
                    continue
                namesakes = exact or [o for o in namesakes if not norm_ym(o.get("dob"))]
            accounted.update(id(o) for o in namesakes)
            if not namesakes:
                disc("supplied but not on registry", p)
            elif len(namesakes) == 1:
                disc("identity matched on name only: no date of birth or officer ID to confirm it", p, namesakes[0])
            else:
                disc(f"ambiguous: {len(namesakes)} registry officers share this name", p,
                     candidates=[o.get("officer_id") for o in namesakes])
            continue

        # Check shortened / misspelled potential matches against remaining registry records
        fuzzy = []
        for o in reg:
            if id(o) in accounted:
                continue
            o_ym = norm_ym(o.get("dob"))
            if p_ym and o_ym and p_ym != o_ym:
                continue
            if _is_potential_name_match(p.get("name") or "", o.get("name") or "", same_dob=bool(p_ym and p_ym == o_ym)):
                fuzzy.append(o)
        if fuzzy:
            accounted.update(id(o) for o in fuzzy)
            cands = [_candidate_summary(o, role) for o in fuzzy]
            cand_names = ", ".join(c["name"] for c in cands if c.get("name"))
            disc(f"potential name match on registry ({cand_names}): confirm official full name",
                 p, fuzzy[0] if len(fuzzy) == 1 else None, candidate_records=cands)
        else:
            disc("supplied but not on registry", p)

    for o in reg:
        if id(o) not in accounted and (not o.get("officer_id") or o.get("officer_id") not in links.values()):
            disc("on registry but not supplied", o=o)
    return out, links


def reconcile_ownership(shareholders: list[dict], policy: Policy) -> dict:
    """BR-D10: percentages must be shown and sum to 100 within the policy tolerance (percentage
    points). With no tolerance configured, any gap from 100 is flagged."""
    missing = [s.get("name") for s in shareholders if s.get("pct") is None]
    total = sum(Decimal(str(s["pct"])) for s in shareholders if s.get("pct") is not None)
    tol = policy.get("tolerances.ownership_percentage_points")
    tol_d = Decimal(0) if tol is NOT_CONFIGURED else Decimal(str(tol))
    gap = abs(Decimal(100) - total)
    issues = [f"ownership percentage missing for {m}" for m in missing]
    if gap > tol_d:
        issues.append(f"ownership totals {total}% (gap {gap} pts exceeds tolerance "
                      f"{'NOT CONFIGURED' if tol is NOT_CONFIGURED else tol})")
    return {"total_pct": float(total), "gap_pts": float(gap), "reconciled": not issues,
            "issues": issues, "policy_version": policy.version}


def compare_psc_bands(supplied: list[dict], registry: list[dict]) -> list[dict]:
    """When registry shareholders carry Companies House PSC ownership bands (pct_min/pct_max), flag
    any matched supplied shareholder whose declared percentage falls outside the statutory band."""
    reg_by_name = {norm_name(r.get("name", "")): r for r in (registry or []) if r.get("name")}
    out = []
    for s in supplied or []:
        name, pct = s.get("name"), s.get("pct")
        if not name or pct is None:
            continue
        reg = reg_by_name.get(norm_name(name))
        if not reg:
            continue
        lo, hi = reg.get("pct_min"), reg.get("pct_max")
        if lo is not None and hi is not None:
            val = float(pct)
            if val < float(lo) - 1e-6 or val > float(hi) + 1e-6:
                band = reg.get("ownership_band") or f"{lo}-{hi}%"
                out.append({
                    "field": "shareholder_pct",
                    "supplied": f"{name} ({val:g}%)",
                    "registry": f"{reg['name']} ({band})",
                    "issue": "outside PSC ownership band",
                })
    return out


def enrich_discrepancy_candidates(discrepancies: list[dict], registry: dict) -> list[dict]:
    """Attach structured `candidate_records` from `registry` onto name-only, ambiguous, and potential-match
    discrepancies so the Onboarding Analyst UI can adopt read-only Companies House records in one click."""
    reg_directors = [o for o in _people(registry.get("officers") or registry.get("directors") or [])
                     if o.get("role", "director") == "director"]
    reg_shareholders = _people(registry.get("shareholders", []))
    out: list[dict] = []
    for d in discrepancies or []:
        row = dict(d)
        field = row.get("field")
        if field in ("director", "shareholder") and not row.get("candidate_records"):
            pool = reg_directors if field == "director" else reg_shareholders
            cands: list[dict] = []
            if row.get("candidates"):
                want_ids = {str(cid).upper() for cid in row["candidates"] if cid}
                cands = [_candidate_summary(o, field) for o in pool
                         if o.get("officer_id") and str(o["officer_id"]).upper() in want_ids]
            elif row.get("officer_id"):
                cands = [_candidate_summary(o, field) for o in pool
                         if o.get("officer_id") and str(o["officer_id"]).upper() == str(row["officer_id"]).upper()]
            elif row.get("registry"):
                cands = [_candidate_summary(o, field) for o in pool
                         if norm_name(o.get("name", "")) == norm_name(row["registry"])]
            if cands:
                row["candidate_records"] = cands
        out.append(row)
    return out


def official_record_for_officer_id(registry: dict, officer_id: str) -> dict | None:
    if not officer_id:
        return None
    want = str(officer_id).upper()
    pool = (_people(registry.get("officers") or registry.get("directors") or [])
            + _people(registry.get("shareholders", [])))
    return next((o for o in pool if o.get("officer_id") and str(o["officer_id"]).upper() == want), None)


def compare_all(supplied: dict, registry: dict, policy: Policy) -> dict:
    """Full comparison: entity fields, directors, shareholders, PSC bands, ownership percentages."""
    disc = compare_entity(supplied.get("entity", {}), registry.get("entity", {}))
    reg_directors = registry.get("officers") or registry.get("directors") or []
    reg_directors = [o for o in _people(reg_directors) if o.get("role", "director") == "director"]
    reg_shareholders = _people(registry.get("shareholders", []))
    d, links = compare_people("director", supplied.get("directors", []), reg_directors)
    s, links2 = compare_people("shareholder", supplied.get("shareholders", []), reg_shareholders)
    disc += d + s + compare_psc_bands(supplied.get("shareholders", []), reg_shareholders)
    links.update(links2)

    # Collect active individual directors / individual PSCs on Companies House omitted by the dealer
    omitted_by_key: dict[tuple[str, str], dict] = {}
    for entry in disc:
        if entry.get("issue") != "on registry but not supplied":
            continue
        pool = reg_directors if entry["field"] == "director" else reg_shareholders
        raw_match = next(
            (r for r in pool
             if (entry.get("officer_id") and r.get("officer_id") == entry.get("officer_id"))
             or norm_name(r.get("name", "")) == norm_name(entry.get("registry") or "")),
            None,
        )
        if not raw_match or raw_match.get("corporate"):
            continue
        key = (norm_name(raw_match.get("name") or ""), norm_ym(raw_match.get("dob")))
        if not key[0]:
            continue
        existing = omitted_by_key.get(key)
        role_name = "director" if entry["field"] == "director" else "shareholder"
        if existing:
            if role_name not in existing["roles"]:
                existing["roles"].append(role_name)
            if not existing.get("officer_id") and raw_match.get("officer_id"):
                existing["officer_id"] = raw_match["officer_id"]
            if not existing.get("dob") and raw_match.get("dob"):
                existing["dob"] = raw_match["dob"]
            if not existing.get("nationality") and raw_match.get("nationality"):
                existing["nationality"] = raw_match["nationality"]
        else:
            omitted_by_key[key] = {
                "name": raw_match.get("name"),
                "roles": [role_name],
                "officer_id": raw_match.get("officer_id"),
                "dob": raw_match.get("dob"),
                "nationality": raw_match.get("nationality"),
            }

    own = reconcile_ownership([x for x in (supplied.get("shareholders") or []) if not x.get("dismissed")], policy)
    return {
        "discrepancies": disc,
        "ownership": own,
        "links": links,
        "unmatched_registry_individuals": list(omitted_by_key.values()),
        "matches": not disc and own["reconciled"],
    }

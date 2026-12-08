"""Registry comparison (REQ-020/021, BR-D01) and ownership reconciliation (REQ-022, BR-D10).
Discrepancies are reported for the case owner to resolve; nothing here resolves them."""
import re
from decimal import Decimal

from .policy import NOT_CONFIGURED, Policy

_SUFFIX = re.compile(r"\b(limited|ltd|plc|llp)\.?$")


def norm_name(s: str) -> str:
    s = re.sub(r"[^\w\s&]", " ", (s or "").lower())
    s = re.sub(r"\s+", " ", s).strip()
    return _SUFFIX.sub("ltd", s).strip()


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


def compare_people(role: str, supplied: list[dict], registry: list) -> tuple[list[dict], dict]:
    """Link supplied parties to registry officers (party-identity spec). A link needs an equal
    officer ID, or an equal name plus an equal date of birth. A name-only match, or a name shared by
    several officers, is a discrepancy for the case owner; it is never written as a link.
    Returns (discrepancies, links {party_id: officer_id})."""
    reg = _people(registry)
    out, links, accounted = [], {}, set()

    def disc(issue, p=None, o=None, **kw):
        out.append({"field": role, "supplied": p and p["name"], "registry": o and o["name"], "issue": issue,
                    "party_id": p and p.get("party_id"), "officer_id": o and o.get("officer_id"), **kw})

    for p in supplied or []:
        if p.get("ch_officer_id"):
            o = next((o for o in reg if o.get("officer_id") and
                      str(o["officer_id"]).upper() == str(p["ch_officer_id"]).upper()), None)
            if o:
                links[p["party_id"]] = o["officer_id"]
                accounted.add(id(o))
            else:
                disc("supplied officer ID not on registry", p)
            continue
        namesakes = [o for o in reg if norm_name(o["name"]) == norm_name(p["name"])]
        if p.get("dob"):                    # officers with a different DOB are other people
            exact = [o for o in namesakes if o.get("dob") == p["dob"]]
            if len(exact) == 1 and exact[0].get("officer_id"):
                links[p["party_id"]] = exact[0]["officer_id"]
                accounted.add(id(exact[0]))
                continue
            namesakes = exact or [o for o in namesakes if not o.get("dob")]
        accounted.update(id(o) for o in namesakes)
        if not namesakes:
            disc("supplied but not on registry", p)
        elif len(namesakes) == 1:
            disc("identity matched on name only: no date of birth or officer ID to confirm it", p, namesakes[0])
        else:
            disc(f"ambiguous: {len(namesakes)} registry officers share this name", p,
                 candidates=[o.get("officer_id") for o in namesakes])
    for o in reg:
        if id(o) not in accounted and o.get("officer_id") not in links.values():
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


def compare_all(supplied: dict, registry: dict, policy: Policy) -> dict:
    """Full comparison: entity fields, directors, shareholders, PSC bands, ownership percentages."""
    disc = compare_entity(supplied.get("entity", {}), registry.get("entity", {}))
    reg_directors = registry.get("officers") or registry.get("directors") or []
    reg_directors = [o for o in _people(reg_directors) if o.get("role", "director") == "director"]
    d, links = compare_people("director", supplied.get("directors", []), reg_directors)
    s, links2 = compare_people("shareholder", supplied.get("shareholders", []), registry.get("shareholders", []))
    disc += d + s + compare_psc_bands(supplied.get("shareholders", []), registry.get("shareholders", []))
    links.update(links2)
    own = reconcile_ownership(supplied.get("shareholders", []), policy)
    return {"discrepancies": disc, "ownership": own, "links": links, "matches": not disc and own["reconciled"]}

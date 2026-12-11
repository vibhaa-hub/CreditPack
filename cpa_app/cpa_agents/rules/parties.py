"""Party identity (REQ-009/010, BR-D02): one unique party ID per person or company in a case.

Every layer (register, check results, hits, dispositions, exceptions, registry links, screening)
refers to a party by its ID, never by its name: two people can share a name in Companies House,
bureau, screening and KYC data. This module is the one place that decides "same party or not".

  P-0          the dealer entity, synthesised from the case header (company_number = registered number)
  P-1, P-2...  every other party, assigned in order by record_party; never reused (party_seq)

Same party only on: an explicit party ID, an equal officer ID or company number, or an equal name
plus an equal date of birth. A shared name alone never merges; it raises a possible duplicate for the
case owner to resolve (confirm distinct, or merge)."""
from .registry import norm_name, norm_ym

ENTITY_ID = "P-0"
IDENTIFIERS = ("dob", "ch_officer_id", "company_number")      # differing values = different parties
DETAILS = ("nationality", "address")                          # informative; never decide identity


def entity(state: dict) -> dict:
    return {"party_id": ENTITY_ID, "name": state.get("dealer_name") or "dealer entity", "roles": ["entity"],
            "individual": False, "company_number": state.get("registered_number"), "source": "case registration",
            "name_resolved": state.get("entity_name_resolved", True)}


def party_list(state: dict) -> list[dict]:
    """The entity (P-0) followed by every recorded party."""
    return [entity(state)] + [dict(p) for p in state.get("parties") or []]


def find(state: dict, party_id: str) -> dict | None:
    pid = (party_id or "").strip().upper()
    return next((p for p in party_list(state) if p["party_id"] == pid), None)


def label(p: dict) -> str:
    return f"{p['name']} ({p['party_id']})"


def roster(state: dict) -> list[dict]:
    """What a refusal shows so the caller can pick a valid ID."""
    return [{"party_id": p["party_id"], "name": p["name"], "roles": p.get("roles", [])} for p in party_list(state)]


def unknown(state: dict, party_id: str) -> dict:
    return {"status": "error", "message": f"unknown party {party_id!r}: use a party_id from the list "
                                          "(parties are identified by ID, never by name)",
            "parties": roster(state)}


def _dob_same(a_val, b_val) -> bool:
    aym, bym = norm_ym(a_val), norm_ym(b_val)
    if not aym or not bym or aym != bym:
        return False
    sa, sb = str(a_val).strip(), str(b_val).strip()
    if len(sa) >= 10 and len(sb) >= 10 and sa[4:5] == "-" and sb[4:5] == "-":
        return sa[:10] == sb[:10]
    return True


def _dob_conflicts(a_val, b_val) -> bool:
    if not a_val or not b_val:
        return False
    return not _dob_same(a_val, b_val)


def _conflicts(a: dict, b: dict) -> list[str]:
    out: list[str] = []
    for k in IDENTIFIERS:
        if not (a.get(k) and b.get(k)):
            continue
        if k == "dob":
            if _dob_conflicts(a[k], b[k]):
                out.append(f"{k}: {a[k]} vs {b[k]}")
        elif str(a[k]).strip().upper() != str(b[k]).strip().upper():
            out.append(f"{k}: {a[k]} vs {b[k]}")
    return out


def _same(a: dict, b: dict, key: str) -> bool:
    if not (a.get(key) and b.get(key)):
        return False
    if key == "dob":
        return _dob_same(a[key], b[key])
    return str(a[key]).strip().upper() == str(b[key]).strip().upper()


def resolve(parties: list[dict], cand: dict) -> dict:
    """Decide whether `cand` is an existing party. Returns
    {"action": "update"|"new"|"error", "party_id", "possible_duplicates": [ids], "message"}."""
    if cand.get("party_id"):
        pid = cand["party_id"].strip().upper()
        p = next((x for x in parties if x["party_id"] == pid), None)
        if p is None:
            return {"action": "error", "message": f"unknown party {pid!r}"}
        if c := _conflicts(p, cand):
            return {"action": "error", "message": f"conflicting identifier for {pid}: {'; '.join(c)}"}
        return {"action": "update", "party_id": pid, "possible_duplicates": []}
    for key in ("ch_officer_id", "company_number"):
        for p in parties:
            if _same(p, cand, key):
                if c := _conflicts(p, cand):
                    return {"action": "error", "message": f"{key} matches {p['party_id']} but {'; '.join(c)}"}
                return {"action": "update", "party_id": p["party_id"], "possible_duplicates": []}
    name = norm_name(cand.get("name", ""))
    namesakes = [p for p in parties if norm_name(p.get("name", "")) == name]
    for p in namesakes:
        if _same(p, cand, "dob") and not _conflicts(p, cand):
            return {"action": "update", "party_id": p["party_id"], "possible_duplicates": []}
    dups = [p["party_id"] for p in namesakes if not _conflicts(p, cand)]   # nothing tells them apart
    return {"action": "new", "party_id": None, "possible_duplicates": dups}


def next_id(state: dict) -> tuple[str, int]:
    seq = int(state.get("party_seq") or 0)
    seen = [int(p["party_id"].split("-")[1]) for p in state.get("parties") or [] if p.get("party_id", "").startswith("P-")]
    n = max([seq] + seen) + 1
    return f"P-{n}", n


def _num(pid: str) -> int:
    return int(pid.split("-")[1])


def merge(state: dict, a: str, b: str) -> tuple[dict | None, str | None]:
    """Merge two parties the case owner says are one. Keeps the lower ID; returns (state delta, error).
    Every check, hit, disposition, exception, verification and registry discrepancy of the dropped
    party moves to the kept one."""
    pa, pb = find(state, a), find(state, b)
    if not pa or not pb:
        return None, f"unknown party {a if not pa else b!r}"
    if pa["party_id"] == pb["party_id"]:
        return None, "cannot merge a party with itself"
    if ENTITY_ID in (pa["party_id"], pb["party_id"]):
        return None, "the dealer entity (P-0) cannot be merged"
    if c := _conflicts(pa, pb):
        return None, f"conflicting identifiers: {'; '.join(c)}"
    keep, drop = sorted((pa, pb), key=lambda p: _num(p["party_id"]))
    k, d = keep["party_id"], drop["party_id"]
    merged = dict(keep)
    merged["roles"] = sorted(set(keep.get("roles") or []) | set(drop.get("roles") or []))
    for f in IDENTIFIERS + DETAILS + ("pct",):
        if merged.get(f) in (None, "") and drop.get(f) not in (None, ""):
            merged[f] = drop[f]
    merged["merged_from"] = (keep.get("merged_from") or []) + [d]

    def move(rows):
        return [{**r, "party_id": k, "party_name": merged["name"]} if r.get("party_id") == d else r
                for r in rows or []]

    delta = {"parties": [merged if p["party_id"] == k else p for p in state.get("parties") or [] if p["party_id"] != d]}
    for key in ("checks", "hits_open", "hit_dispositions", "verifications", "registry_discrepancies"):
        if state.get(key):
            delta[key] = move(state[key])
    if state.get("exceptions"):
        delta["exceptions"] = [{**e, "item": k + e["item"][len(d):]} if str(e.get("item", "")).startswith(d + "/") else e
                               for e in state["exceptions"]]
    return delta, None

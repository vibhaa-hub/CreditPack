"""UK Companies House Public Data API adapter (zero-cost REST API key)."""
from __future__ import annotations

import copy
import hashlib
import os
import re
import threading
import time
from typing import Any

import httpx

from ._http import COMPANY_TYPES, make_client, normalise_officer_name, parse_psc_ownership

PROVIDER_NAME = "Companies House"
DEFAULT_BASE_URL = "https://api.companieshouse.gov.uk"
DEFAULT_CACHE_TTL = 300.0

_LOCK = threading.Lock()
_CACHE: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()


def _format_company_number(registered_number: str) -> str:
    s = (registered_number or "").strip().upper()
    if not s:
        return ""
    return s.zfill(8) if s.isdigit() and len(s) < 8 else s


def _format_address(addr: dict[str, Any]) -> str | None:
    if not addr:
        return None
    parts = [
        addr.get("premises"),
        addr.get("address_line_1"),
        addr.get("address_line_2"),
        addr.get("locality"),
        addr.get("region"),
        addr.get("postal_code"),
        addr.get("country"),
    ]
    cleaned = [str(p).strip() for p in parts if p and str(p).strip()]
    return ", ".join(cleaned) if cleaned else None


def _map_legal_form(raw_type: str | None) -> str | None:
    if not raw_type:
        return None
    key = raw_type.strip().lower()
    return COMPANY_TYPES.get(key, raw_type.replace("-", " ").capitalize())


def _officer(item: dict[str, Any], name: str) -> dict[str, Any]:
    """An active director with its Companies House officer ID and date of birth (YYYY-MM), so the
    registry comparison can link a supplied party by name plus date of birth, never by name alone."""
    out: dict[str, Any] = {"name": name, "role": "director"}
    link = ((item.get("links") or {}).get("officer") or {}).get("appointments") or ""
    m = re.match(r"^/officers/([^/]+)/appointments", link)
    if m:
        out["officer_id"] = m.group(1)
    dob = item.get("date_of_birth") or {}
    if dob.get("year") and dob.get("month"):
        out["dob"] = f"{int(dob['year']):04d}-{int(dob['month']):02d}"
    if item.get("nationality"):
        out["nationality"] = item["nationality"]
    return out


def _psc_display_name(item: dict[str, Any]) -> tuple[str, bool]:
    kind = (item.get("kind") or "").lower()
    is_corp = "corporate" in kind or "legal-person" in kind
    elems = item.get("name_elements") or {}
    if not is_corp and elems.get("surname") and elems.get("forename"):
        raw = f"{elems['surname']}, {elems['forename']} {elems.get('middle_name') or ''}".strip()
        return normalise_officer_name(raw, corporate=False), False
    return normalise_officer_name(item.get("name") or "", corporate=is_corp), is_corp


def _extract_psc_id(item: dict[str, Any]) -> str | None:
    self_link = str(((item.get("links") or {}).get("self") or "")).strip().rstrip("/")
    if "/persons-with-significant-control/" in self_link:
        tail = self_link.rsplit("/", 1)[-1].strip()
        if tail:
            return f"PSC-{tail}"
    return None


def _get_optional_json(client: httpx.Client, url: str) -> dict[str, Any]:
    try:
        r = client.get(url)
        if r.status_code == 200:
            data = r.json()
            return data if isinstance(data, dict) else {}
        return {}
    except (httpx.HTTPError, ValueError):
        return {}


def _get_paginated_items(client: httpx.Client, endpoint_url: str, *, page_size: int = 100,
                         max_pages: int = 20, strict: bool = False) -> list[dict[str, Any]]:
    """Fetch all pages from a Companies House list endpoint (`items_per_page` + `start_index`)."""
    all_items: list[dict[str, Any]] = []
    for page in range(max_pages):
        start_index = page * page_size
        sep = "&" if "?" in endpoint_url else "?"
        url = f"{endpoint_url}{sep}items_per_page={page_size}"
        if start_index > 0:
            url = f"{url}&start_index={start_index}"
        payload = _get_optional_json(client, url)
        if strict and not isinstance(payload.get("items"), list):
            raise ValueError("registry list unavailable")
        items = [x for x in (payload.get("items") or []) if isinstance(x, dict)]
        if not items:
            break
        all_items.extend(items)
        total = payload.get("total_results")
        if len(items) < page_size:
            break
        if isinstance(total, int) and (start_index + len(items)) >= total:
            break
    if strict and isinstance(payload.get("total_results"), int) and len(all_items) < payload["total_results"]:
        raise ValueError("incomplete registry list")
    return all_items


def lookup(registered_number: str, *, transport: httpx.BaseTransport | None = None,
           clock=time.monotonic) -> dict[str, Any]:
    """Fetch and normalise the UK Companies House record for `registered_number`.
    Returns `record: None` cleanly when unconfigured, unknown (404), or unreachable."""
    num = _format_company_number(registered_number)
    if not num:
        return {"record": None, "provider": PROVIDER_NAME, "reason": "empty_registered_number"}

    api_key = (os.getenv("COMPANIES_HOUSE_API_KEY") or "").strip()
    if not api_key:
        return {"record": None, "provider": PROVIDER_NAME, "reason": "api_key_unconfigured"}

    ttl = float(os.getenv("CPA_CH_CACHE_TTL") or DEFAULT_CACHE_TTL)
    cache_key = (hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:12], num)
    if transport is None and ttl > 0:
        with _LOCK:
            hit = _CACHE.get(cache_key)
            if hit and (clock() - hit[0]) < ttl:
                return copy.deepcopy(hit[1])

    base = (os.getenv("COMPANIES_HOUSE_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    try:
        with make_client(transport=transport, auth=(api_key, ""), headers={"Accept": "application/json"}) as client:
            prof_resp = client.get(f"{base}/company/{num}")
            if prof_resp.status_code == 404:
                out = {"record": None, "provider": PROVIDER_NAME, "reason": "not_found"}
                if transport is None and ttl > 0:
                    with _LOCK:
                        _CACHE[cache_key] = (clock(), copy.deepcopy(out))
                return out
            if prof_resp.status_code != 200:
                return {"record": None, "provider": PROVIDER_NAME, "reason": f"http_{prof_resp.status_code}"}
            profile = prof_resp.json()
            if not isinstance(profile, dict) or not profile.get("company_name"):
                return {"record": None, "provider": PROVIDER_NAME, "reason": "invalid_payload"}

            officer_items = _get_paginated_items(client, f"{base}/company/{num}/officers")
            psc_items = _get_paginated_items(client, f"{base}/company/{num}/persons-with-significant-control")
            charges_payload = _get_optional_json(client, f"{base}/company/{num}/charges?items_per_page=100")
            insolvency_payload = _get_optional_json(client, f"{base}/company/{num}/insolvency")
    except (httpx.HTTPError, ValueError):
        return {"record": None, "provider": PROVIDER_NAME, "reason": "upstream_error"}

    directors, officers, shareholders = _parse_people(officer_items, psc_items)
    charge_items = charges_payload.get("items") or []
    charges_total = int(charges_payload.get("total_count") or len(charge_items))
    charges_satisfied = int(
        charges_payload.get("satisfied_count")
        or sum(1 for c in charge_items if (c.get("status") or "").lower() in ("satisfied", "fully-satisfied"))
    )
    charges_part_satisfied = int(charges_payload.get("part_satisfied_count") or 0)
    charges_outstanding = max(0, charges_total - charges_satisfied)

    insolvency_cases = insolvency_payload.get("cases") or []
    has_insolvency = bool(profile.get("has_insolvency_history") or insolvency_cases)

    company_num = profile.get("company_number") or num
    record: dict[str, Any] = {
        "entity": {
            "name": profile.get("company_name"),
            "registered_number": company_num,
            "registered_address": _format_address(profile.get("registered_office_address") or {}),
            "legal_form": _map_legal_form(profile.get("type")),
        },
        "verification_url": f"https://find-and-update.company-information.service.gov.uk/company/{company_num}",
        "directors": directors,
        "officers": officers,
        "shareholders": shareholders,
        "psc_only": True,
        "status": profile.get("company_status") or "unknown",
        "date_of_creation": profile.get("date_of_creation"),
        "sic_codes": [str(c) for c in (profile.get("sic_codes") or [])],
        "accounts_overdue": bool((profile.get("accounts") or {}).get("overdue")),
        "confirmation_statement_overdue": bool((profile.get("confirmation_statement") or {}).get("overdue")),
        "charges": {
            "total": charges_total,
            "outstanding": charges_outstanding,
            "satisfied": charges_satisfied,
            "part_satisfied": charges_part_satisfied,
        },
        "has_insolvency_history": has_insolvency,
        "insolvency_cases": len(insolvency_cases),
    }

    result = {"record": record, "provider": PROVIDER_NAME}
    if transport is None and ttl > 0:
        with _LOCK:
            _CACHE[cache_key] = (clock(), copy.deepcopy(result))
    return result


def _parse_people(officer_items, psc_items):
    directors: list[str] = []
    officers: list[dict[str, Any]] = []
    seen_directors: set[str] = set()
    seen_officer_keys: set[tuple[str, str, str]] = set()
    for item in officer_items:
        if item.get("resigned_on"):
            continue
        role = (item.get("officer_role") or "").lower()
        if "director" not in role:
            continue
        is_corp = "corporate" in role
        name = normalise_officer_name(item.get("name") or "", corporate=is_corp)
        if name:
            off = _officer(item, name)
            if is_corp:
                off["corporate"] = True
            okey = (str(off.get("officer_id") or ""), name.lower(), str(off.get("dob") or ""))
            if okey not in seen_officer_keys:
                seen_officer_keys.add(okey)
                officers.append(off)
        if name and name.lower() not in seen_directors:
            seen_directors.add(name.lower())
            directors.append(name)

    shareholders: list[dict[str, Any]] = []
    seen_pscs: set[tuple[str, str, str]] = set()
    for item in psc_items:
        if item.get("ceased_on") or item.get("ceased"):
            continue
        name, is_corp = _psc_display_name(item)
        if not name:
            continue
        psc_id = _extract_psc_id(item)
        dob_raw = item.get("date_of_birth") or {}
        psc_dob = (
            f"{int(dob_raw['year']):04d}-{int(dob_raw['month']):02d}"
            if (not is_corp and dob_raw.get("year") and dob_raw.get("month"))
            else None
        )
        psc_key = (psc_id or "", name.lower(), psc_dob or "")
        if psc_key in seen_pscs:
            continue
        seen_pscs.add(psc_key)
        natures = [str(n) for n in (item.get("natures_of_control") or []) if n]
        band_info = parse_psc_ownership(natures)
        sh_entry: dict[str, Any] = {
            "name": name,
            "pct": None,
            "ownership_band": band_info["ownership_band"],
            "pct_min": band_info["pct_min"],
            "pct_max": band_info["pct_max"],
            "natures_of_control": natures,
            "corporate": is_corp,
        }
        if psc_id:
            sh_entry["officer_id"] = psc_id
            sh_entry["psc_id"] = psc_id
        if psc_dob:
            sh_entry["dob"] = psc_dob
        if not is_corp and item.get("nationality"):
            sh_entry["nationality"] = item["nationality"]
        shareholders.append(sh_entry)

    return directors, officers, shareholders


def refresh_lists(registered_number, scopes, *, transport=None):
    """Return only independently fetched lists. Never put partial records in the full cache."""
    num = _format_company_number(registered_number)
    key = (os.getenv("COMPANIES_HOUSE_API_KEY") or "").strip()
    if not key or not num or not scopes or set(scopes) - {"officers", "shareholders"}:
        return {"record": None, "reason": "invalid_scope_or_configuration"}
    base = (os.getenv("COMPANIES_HOUSE_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
    try:
        with make_client(transport=transport, auth=(key, ""), headers={"Accept": "application/json"}) as client:
            url = f"{base}/company/{num}"
            officers = _get_paginated_items(client, url + "/officers", strict=True) if "officers" in scopes else []
            psc = _get_paginated_items(client, url + "/persons-with-significant-control", strict=True) if "shareholders" in scopes else []
        names, people, owners = _parse_people(officers, psc)
    except (httpx.HTTPError, ValueError, TypeError):
        return {"record": None, "reason": "upstream_error"}
    data = {}
    if "officers" in scopes:
        data.update(officers=people, directors=names)
    if "shareholders" in scopes:
        data.update(shareholders=owners, psc_only=True)
    return {"record": data, "provider": PROVIDER_NAME}

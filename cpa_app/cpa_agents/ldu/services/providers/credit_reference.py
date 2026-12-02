"""Zero-cost Public Registry Credit Check adapter (`public_proxy` default, `unavailable` optional).

Replaces the commercial credit-bureau stub without requiring paid Experian/Equifax API contracts:
- `public_proxy` (default): combines Companies House statutory credit-risk signals (company status,
  outstanding charges/mortgages, insolvency cases, overdue accounts, overdue confirmation statement)
  with *The Gazette* insolvency notices when reachable, clearly attributed as public registry indicators.
- `unavailable`: returns `record: None` so `tools/bureau.py` triggers the manual credit report upload
  path (`REQ-092`).
"""
from __future__ import annotations

import os
import urllib.parse
from datetime import date
from typing import Any

import httpx

from . import companies_house
from ._http import make_client
from .adverse_media import DEFAULT_GAZETTE_URL

PROVIDER_NAME = "UK Public Registry Indicators (Companies House / The Gazette)"


def _gazette_notice_count(registered_number: str, company_name: str,
                          transport: httpx.BaseTransport | None) -> tuple[int | None, str]:
    gazette_url = (os.getenv("CPA_GAZETTE_URL") or DEFAULT_GAZETTE_URL).strip()
    if not gazette_url:
        return None, "disabled"
    params = urllib.parse.urlencode({"text": f'"{registered_number}"', "results-page-size": "10"})
    try:
        with make_client(transport=transport, timeout=6.0, headers={"Accept": "application/json"}) as client:
            r = client.get(f"{gazette_url}?{params}")
            if r.status_code != 200 or "json" not in (r.headers.get("content-type") or "").lower():
                return None, "unavailable"
            payload = r.json()
    except (httpx.HTTPError, ValueError):
        return None, "unavailable"

    entries = payload.get("entry") if isinstance(payload, dict) else None
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        return 0, "checked"
    num_low = registered_number.lower()
    name_low = (company_name or "").lower()
    matched = sum(
        1 for e in entries
        if num_low in f"{e.get('title', '')} {e.get('content', '')}".lower()
        or (name_low and name_low in f"{e.get('title', '')} {e.get('content', '')}".lower())
    )
    return matched, "checked"


def lookup(registered_number: str, *, transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    mode = (os.getenv("CPA_CREDIT_REFERENCE_MODE") or "public_proxy").strip().lower()
    if mode == "unavailable":
        return {"record": None, "provider": PROVIDER_NAME, "reason": "mode_unavailable"}

    ch = companies_house.lookup(registered_number, transport=transport)
    ch_rec = ch.get("record")
    if not ch_rec:
        return {"record": None, "provider": PROVIDER_NAME, "reason": ch.get("reason", "company_unavailable")}

    entity = ch_rec.get("entity") or {}
    company_num = entity.get("registered_number") or (registered_number or "").strip()
    company_name = entity.get("name") or ""
    status = (ch_rec.get("status") or "unknown").lower()
    accounts_overdue = bool(ch_rec.get("accounts_overdue"))
    cs_overdue = bool(ch_rec.get("confirmation_statement_overdue"))
    has_insolvency = bool(ch_rec.get("has_insolvency_history"))
    insolvency_cases = int(ch_rec.get("insolvency_cases") or 0)
    charges = ch_rec.get("charges") or {}
    charges_total = int(charges.get("total") or 0)
    charges_outstanding = int(charges.get("outstanding") or 0)

    gaz_count, gaz_status = _gazette_notice_count(company_num, company_name, transport)

    if status != "active" or has_insolvency or (gaz_count is not None and gaz_count > 0):
        risk_band = "adverse_public_notice"
    elif accounts_overdue or cs_overdue:
        risk_band = "elevated_public_risk"
    else:
        risk_band = "low_public_risk"

    record: dict[str, Any] = {
        "provider": PROVIDER_NAME,
        "basis": "public_registry_proxy",
        "note": "Public statutory risk indicators only (not a commercial Experian/Equifax bureau score).",
        "registered_number": company_num,
        "company_status": status,
        "risk_band": risk_band,
        "accounts_overdue": accounts_overdue,
        "confirmation_statement_overdue": cs_overdue,
        "charges_total": charges_total,
        "charges_outstanding": charges_outstanding,
        "has_insolvency_history": has_insolvency,
        "insolvency_cases": insolvency_cases,
        "gazette_insolvency_notices": gaz_count,
        "gazette_status": gaz_status,
        "as_at": date.today().isoformat(),
    }
    return {"record": record, "provider": PROVIDER_NAME}

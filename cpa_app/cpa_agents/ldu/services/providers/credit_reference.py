"""Zero-cost Public Registry Credit Check adapter (`public_proxy` default, `unavailable` optional).

Replaces the commercial credit-bureau stub without requiring paid Experian/Equifax API contracts:
- `public_proxy` (default): combines Companies House statutory credit-risk signals (company status,
  outstanding charges/mortgages, insolvency cases, overdue accounts, overdue confirmation statement)
  with *The Gazette*'s dedicated company-number notice endpoint (`/company/{registered_number}/data.json`),
  clearly attributed as public registry indicators.
- `manual` (alias `unavailable`): no lookup; returns `record: None` so the case owner uploads the
  dealer's credit report and records it in the workbench (Record credit report, `REQ-092`).
An unrecognised mode is treated as `manual`, never silently as a lookup.
"""
from __future__ import annotations

import os
from datetime import date
from typing import Any

import httpx

from . import companies_house
from .adverse_media import query_gazette_company

PROVIDER_NAME = "UK Public Registry Indicators (Companies House / The Gazette)"
MANUAL_MODES = ("manual", "unavailable")


def _gazette_company_notices(
    registered_number: str,
    transport: httpx.BaseTransport | None,
) -> tuple[int | None, str, list[dict[str, str]]]:
    gazette_cfg = os.getenv("CPA_GAZETTE_URL")
    if gazette_cfg is not None and not gazette_cfg.strip():
        return None, "disabled", []
    ok, hits = query_gazette_company(registered_number, transport=transport)
    if not ok:
        return None, "unavailable", []
    return len(hits), "checked", hits[:3]


def lookup(registered_number: str, *, registry=None, transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    mode = (os.getenv("CPA_CREDIT_REFERENCE_MODE") or "public_proxy").strip().lower()
    if mode in MANUAL_MODES:
        return {"record": None, "provider": "manual credit report", "reason": "mode_manual"}
    if mode != "public_proxy":
        return {"record": None, "provider": "manual credit report", "reason": f"unknown_mode:{mode}"}

    shared = registry and (registry.get("entity") or {}).get("registered_number") == registered_number
    ch = {"record": registry} if shared else companies_house.lookup(registered_number, transport=transport)
    ch_rec = ch.get("record")
    if not ch_rec:
        return {"record": None, "provider": PROVIDER_NAME, "reason": ch.get("reason", "company_unavailable")}

    entity = ch_rec.get("entity") or {}
    company_num = entity.get("registered_number") or (registered_number or "").strip()
    status = (ch_rec.get("status") or "unknown").lower()
    accounts_overdue = bool(ch_rec.get("accounts_overdue"))
    cs_overdue = bool(ch_rec.get("confirmation_statement_overdue"))
    has_insolvency = bool(ch_rec.get("has_insolvency_history"))
    insolvency_cases = int(ch_rec.get("insolvency_cases") or 0)
    charges = ch_rec.get("charges") or {}
    charges_total = int(charges.get("total") or 0)
    charges_outstanding = int(charges.get("outstanding") or 0)

    gaz_count, gaz_status, gaz_notices = _gazette_company_notices(company_num, transport)

    if status != "active" or has_insolvency or (gaz_count is not None and gaz_count > 0):
        risk_band = "adverse_public_notice"
    elif accounts_overdue or cs_overdue:
        risk_band = "elevated_public_risk"
    else:
        risk_band = "low_public_risk"

    evidence_items: list[dict[str, str]] = [
        {
            "source": "Companies House",
            "title": f"Company #{company_num} charges & statutory filings",
            "url": f"https://find-and-update.company-information.service.gov.uk/company/{company_num}/charges",
            "citation": (
                f"Status: {status}; charges {charges_outstanding} outstanding / {charges_total} total; "
                f"insolvency history: {'yes' if has_insolvency else 'no'}"
            ),
        },
    ]
    if gaz_notices:
        for n in gaz_notices:
            item: dict[str, str] = {
                "source": n.get("source") or f"The Gazette (Company #{company_num})",
                "title": n.get("title") or f"Gazette notice for company #{company_num}",
            }
            if n.get("url"):
                item["url"] = n["url"]
            if n.get("citation"):
                item["citation"] = n["citation"]
            if n.get("date"):
                item["date"] = n["date"]
            evidence_items.append(item)
    elif gaz_status == "checked":
        evidence_items.append({
            "source": "The Gazette",
            "title": f"Company #{company_num} official notices (0 adverse notices)",
            "url": f"https://www.thegazette.co.uk/company/{company_num}",
        })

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
        "as_at": ch_rec["retrieved"] if shared else date.today().isoformat(),
        "evidence_items": evidence_items,
    }
    if gaz_notices:
        record["gazette_notices"] = gaz_notices
    return {"record": record, "provider": PROVIDER_NAME}

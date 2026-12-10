"""Zero-cost public Adverse Media & regulatory disqualification screening adapter.

Combines:
1. UK Companies House Disqualified Officers API (when `COMPANIES_HOUSE_API_KEY` is set)
2. The Gazette UK official public record:
   - By exact 8-digit company number (`/company/{registered_number}/data.json`) when a company number is known
   - By Corporate Insolvency (`categorycode=24`) for corporate names without a company number
   - By Personal Insolvency (`categorycode=25`) for individual persons (directors / UBOs)
3. Google News UK RSS filtered for explicit financial-crime / insolvency risk terms in headlines
"""
from __future__ import annotations

from email.utils import parsedate_to_datetime
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from typing import Any

import httpx

from ._http import (
    _LEGAL_SUFFIX,
    make_client,
    norm_search_name,
    normalise_officer_name,
    significant_tokens,
    strip_party_annotations,
)

PROVIDER_NAME = "Public Adverse Media"
DEFAULT_CH_BASE = "https://api.companieshouse.gov.uk"
DEFAULT_GAZETTE_BASE = "https://www.thegazette.co.uk"
DEFAULT_GAZETTE_URL = "https://www.thegazette.co.uk/insolvency/notice/data.json"
DEFAULT_NEWS_RSS_URL = "https://news.google.com/rss/search"

RISK_KEYWORDS = (
    "fraud",
    "money laundering",
    "bribery",
    "sanction",
    "disqualif",
    "winding up",
    "winding-up",
    "liquidat",
    "insolven",
    "administrat",
    "receivership",
    "bankrupt",
    "convict",
    "criminal",
    "jailed",
    "fca fine",
    "enforcement",
    "embezzl",
    "tax evasion",
)

# Category 24 = Corporate Insolvency; 2603/2608/2609 = dissolved disclaimer, director disqualification, strike-off removal
_ADVERSE_COMPANY_CODES = {"2603", "2608", "2609"}
_ADVERSE_CATEGORY_TERMS = (
    "insolven",
    "winding",
    "liquidat",
    "administrat",
    "creditors",
    "moratorium",
    "receivership",
    "bankrupt",
    "disqualif",
    "removed from the register",
    "strike",
)


def _format_company_number(registered_number: str) -> str:
    s = (registered_number or "").strip().upper()
    if not s:
        return ""
    return s.zfill(8) if s.isdigit() and len(s) < 8 else s


def _is_corporate_name(party: str) -> bool:
    s = strip_party_annotations(party or "").strip()
    return bool(_LEGAL_SUFFIX.search(s))


def _strip_corporate_suffix(party: str) -> str:
    s = strip_party_annotations(party or "").strip()
    stripped = _LEGAL_SUFFIX.sub("", s).strip(" ,.-")
    return stripped if len(stripped) >= 3 else s


def _party_matches_text(party: str, text: str, *, allow_first_last: bool = False) -> bool:
    p_norm = norm_search_name(party, strip_legal_suffix=True)
    t_norm = norm_search_name(text, strip_legal_suffix=False)
    if not p_norm or not t_norm:
        return False
    padded_text = f" {t_norm} "
    if f" {p_norm} " in padded_text:
        return True
    sig = significant_tokens(party)
    if len(sig) >= 2 and all(f" {tok} " in padded_text for tok in sig):
        return True
    # Newspapers routinely omit middle names ("Robert Thomas Forrester" -> "Robert Forrester")
    if allow_first_last and len(sig) >= 3 and len(sig[0]) >= 3 and len(sig[-1]) >= 4:
        if f" {sig[0]} {sig[-1]} " in padded_text:
            return True
    return False


def _extract_notice_code(entry: dict[str, Any]) -> str:
    raw = entry.get("f:notice-code")
    if isinstance(raw, dict):
        return str(raw.get("#text") or "").strip()
    return str(raw or "").strip()


def _extract_notice_category(entry: dict[str, Any]) -> str:
    cat = entry.get("category")
    if isinstance(cat, dict):
        return str(cat.get("@term") or "").strip()
    if isinstance(cat, list) and cat:
        first = cat[0]
        return str(first.get("@term") if isinstance(first, dict) else first).strip()
    return str(cat or "").strip()


def _extract_notice_url(entry: dict[str, Any]) -> str:
    links = entry.get("link")
    if isinstance(links, dict):
        links = [links]
    if isinstance(links, list):
        for lnk in links:
            if not isinstance(lnk, dict):
                continue
            href = str(lnk.get("@href") or lnk.get("href") or "").strip()
            rel = str(lnk.get("@rel") or lnk.get("rel") or "").strip()
            if href.startswith("http") and not rel and "/data." not in href and "/id/notice/" not in href:
                return href
    vid = str(entry.get("id") or "").strip()
    if "/id/notice/" in vid:
        return vid.replace("/id/notice/", "/notice/")
    return vid if vid.startswith("http") else ""


def _extract_content_text(entry: dict[str, Any]) -> str:
    c = entry.get("content")
    if isinstance(c, dict):
        c = c.get("$") or c.get("#text") or ""
    raw = re.sub(r"<[^>]+>", " ", str(c or ""))
    return re.sub(r"\s+", " ", raw).strip()


def _is_adverse_company_notice(code: str, category: str) -> bool:
    if code.startswith("24") or code in _ADVERSE_COMPANY_CODES:
        return True
    if code and not code.startswith("24") and code not in _ADVERSE_COMPANY_CODES:
        # Non-adverse company law filings (e.g. 2601 pre-emption offer, 2602 share capital redemption)
        low_cat = category.lower()
        return any(term in low_cat for term in _ADVERSE_CATEGORY_TERMS)
    low_cat = category.lower()
    return any(term in low_cat for term in _ADVERSE_CATEGORY_TERMS) if low_cat else True


def _format_gazette_hit(entry: dict[str, Any], source_label: str, fallback_party: str) -> dict[str, str]:
    raw_title = str(entry.get("title") or "").strip() or f"Gazette notice for {fallback_party}"
    cat = _extract_notice_category(entry)
    code = _extract_notice_code(entry)
    pub = str(entry.get("published") or entry.get("updated") or "")[:10]
    prefix_parts = [p for p in (cat or (f"Notice {code}" if code else ""), pub) if p]
    prefix = f"{' · '.join(prefix_parts)}: " if prefix_parts else ""
    item: dict[str, str] = {
        "source": source_label,
        "title": f"{prefix}{raw_title}"[:180],
        "url": _extract_notice_url(entry),
    }
    if code or cat:
        item["citation"] = " · ".join(p for p in (cat, f"Notice {code}" if code else "") if p)
    if pub:
        item["date"] = pub
    return item


def query_gazette_company(
    registered_number: str,
    *,
    transport: httpx.BaseTransport | None = None,
) -> tuple[bool, list[dict[str, str]]]:
    """Query The Gazette's dedicated company-number feed (`/company/{8_digit_number}/data.json`)
    and filter to adverse corporate insolvency / strike-off / disqualification notices."""
    gazette_cfg = os.getenv("CPA_GAZETTE_URL")
    if gazette_cfg is not None and not gazette_cfg.strip():
        return False, []
    num = _format_company_number(registered_number)
    if not num:
        return False, []

    base = (os.getenv("CPA_GAZETTE_BASE_URL") or DEFAULT_GAZETTE_BASE).rstrip("/")
    url = f"{base}/company/{urllib.parse.quote(num)}/data.json"
    try:
        with make_client(transport=transport, timeout=6.0, headers={"Accept": "application/json"}) as client:
            r = client.get(url)
            if r.status_code != 200 or "json" not in (r.headers.get("content-type") or "").lower():
                return False, []
            payload = r.json()
    except (httpx.HTTPError, ValueError):
        return False, []

    entries = payload.get("entry") if isinstance(payload, dict) else None
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        return True, []

    hits: list[dict[str, str]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        code = _extract_notice_code(entry)
        cat = _extract_notice_category(entry)
        if _is_adverse_company_notice(code, cat):
            hits.append(_format_gazette_hit(entry, f"The Gazette (Company #{num})", num))
    return True, hits


def _check_disqualified_officers(party: str, api_key: str,
                                 transport: httpx.BaseTransport | None) -> tuple[bool, list[dict[str, str]]]:
    base = (os.getenv("COMPANIES_HOUSE_BASE_URL") or DEFAULT_CH_BASE).rstrip("/")
    q = urllib.parse.quote_plus(party)
    p_norm = norm_search_name(party, strip_legal_suffix=True)
    p_sig = significant_tokens(party)
    hits: list[dict[str, str]] = []
    try:
        with make_client(transport=transport, auth=(api_key, ""), headers={"Accept": "application/json"}) as client:
            r = client.get(f"{base}/search/disqualified-officers?q={q}&items_per_page=10")
            if r.status_code != 200:
                return False, []
            payload = r.json()
    except (httpx.HTTPError, ValueError):
        return False, []

    for item in (payload.get("items") if isinstance(payload, dict) else None) or []:
        title = normalise_officer_name(item.get("title") or "", corporate=False)
        t_norm = norm_search_name(title, strip_legal_suffix=True)
        if not t_norm:
            continue
        exact = t_norm == p_norm
        fuzzy = len(p_sig) >= 2 and SequenceMatcher(None, p_norm, t_norm).ratio() >= 0.92
        if exact or fuzzy:
            link_self = ((item.get("links") or {}).get("self") or "").strip()
            url = f"https://find-and-update.company-information.service.gov.uk{link_self}" if link_self else ""
            hits.append({
                "source": "Companies House Disqualified Officers",
                "title": f"Disqualified officer record: {title}",
                "url": url,
            })
    return True, hits[:2]


def _check_gazette(
    party: str,
    registered_number: str,
    transport: httpx.BaseTransport | None,
) -> tuple[bool, str, list[dict[str, str]]]:
    num = _format_company_number(registered_number)
    if num:
        ok, hits = query_gazette_company(num, transport=transport)
        return ok, "The Gazette (Company Number)", hits[:3]

    gazette_url = (os.getenv("CPA_GAZETTE_URL") or DEFAULT_GAZETTE_URL).strip()
    if not gazette_url:
        return False, "The Gazette (Insolvency)", []

    corporate = _is_corporate_name(party)
    query_name = _strip_corporate_suffix(party) if corporate else party
    # Category 24 = Corporate Insolvency; Category 25 = Personal Insolvency
    category_code = "24" if corporate else "25"
    params = urllib.parse.urlencode({
        "text": f'"{query_name}"',
        "categorycode": category_code,
        "results-page-size": "5",
    })
    hits: list[dict[str, str]] = []
    try:
        with make_client(transport=transport, timeout=6.0, headers={"Accept": "application/json"}) as client:
            r = client.get(f"{gazette_url}?{params}")
            if r.status_code != 200 or "json" not in (r.headers.get("content-type") or "").lower():
                return False, "The Gazette (Insolvency)", []
            payload = r.json()
    except (httpx.HTTPError, ValueError):
        return False, "The Gazette (Insolvency)", []

    entries = payload.get("entry") if isinstance(payload, dict) else None
    if isinstance(entries, dict):
        entries = [entries]
    label = "The Gazette (Corporate Insolvency)" if corporate else "The Gazette (Personal Insolvency)"
    for entry in entries or []:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title") or "").strip()
        content = _extract_content_text(entry)
        if _party_matches_text(party, f"{title} {content}"):
            hits.append(_format_gazette_hit(entry, label, party))
    return True, label, hits[:2]


def _format_rss_date(raw_pub: str) -> str:
    if not raw_pub:
        return ""
    try:
        return parsedate_to_datetime(raw_pub).date().isoformat()
    except (TypeError, ValueError):
        return raw_pub[:16].strip()


def _check_news_rss(party: str, transport: httpx.BaseTransport | None) -> tuple[bool, list[dict[str, str]]]:
    rss_base = (os.getenv("CPA_ADVERSE_RSS_URL") or DEFAULT_NEWS_RSS_URL).strip()
    if not rss_base:
        return False, []

    corporate = _is_corporate_name(party)
    core_name = _strip_corporate_suffix(party) if corporate else party
    sig = significant_tokens(party)
    if not corporate and len(sig) >= 3 and len(sig[0]) >= 3 and len(sig[-1]) >= 4:
        short_person = f"{party.split()[0]} {party.split()[-1]}"
        subject_clause = f'("{core_name}" OR "{short_person}")'
    else:
        subject_clause = f'"{core_name}"'

    query = (
        f'{subject_clause} (fraud OR "money laundering" OR bribery OR sanctions '
        f'OR disqualified OR "winding up" OR liquidation OR insolvency OR administration '
        f'OR conviction OR jailed OR "fca fine")'
    )
    params = urllib.parse.urlencode({"q": query, "hl": "en-GB", "gl": "GB", "ceid": "GB:en"})
    hits: list[dict[str, str]] = []
    try:
        with make_client(transport=transport, timeout=8.0) as client:
            r = client.get(f"{rss_base}?{params}")
            if r.status_code != 200 or not r.text.strip():
                return False, []
            root = ET.fromstring(r.text)
    except (httpx.HTTPError, ET.ParseError):
        return False, []

    for item in root.findall("./channel/item")[:15]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub_iso = _format_rss_date((item.findtext("pubDate") or "").strip())
        low = title.lower()
        if _party_matches_text(party, title, allow_first_last=not corporate) and any(k in low for k in RISK_KEYWORDS):
            dated_title = f"{title} ({pub_iso})" if pub_iso else title
            hit: dict[str, str] = {
                "source": "Google News UK RSS",
                "title": dated_title[:180],
                "url": link,
            }
            if pub_iso:
                hit["date"] = pub_iso
            hits.append(hit)
    return True, hits[:3]


def lookup(
    party: str,
    *,
    registered_number: str = "",
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    """Search public disqualification, Gazette insolvency (by company number when supplied),
    and UK risk news sources for `party`."""
    clean = strip_party_annotations(party or "")
    if not clean:
        return {"result": "clear", "sources_searched": [], "hits": [], "provider": PROVIDER_NAME}

    sources_searched: list[str] = []
    hits: list[dict[str, str]] = []

    api_key = (os.getenv("COMPANIES_HOUSE_API_KEY") or "").strip()
    if api_key:
        ok_ch, ch_hits = _check_disqualified_officers(clean, api_key, transport)
        if ok_ch:
            sources_searched.append("Companies House Disqualified Officers")
            hits.extend(ch_hits)

    ok_gaz, gaz_label, gaz_hits = _check_gazette(clean, registered_number, transport)
    if ok_gaz:
        sources_searched.append(gaz_label)
        hits.extend(gaz_hits)

    ok_rss, rss_hits = _check_news_rss(clean, transport)
    if ok_rss:
        sources_searched.append("Google News UK RSS")
        hits.extend(rss_hits)

    if not sources_searched:
        return {
            "result": "unavailable",
            "sources_searched": [],
            "hits": [],
            "provider": PROVIDER_NAME,
        }

    return {
        "result": "potential_match" if hits else "clear",
        "sources_searched": sources_searched,
        "hits": hits[:4],
        "provider": PROVIDER_NAME,
    }

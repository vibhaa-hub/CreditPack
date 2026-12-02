"""Zero-cost public Adverse Media & regulatory disqualification screening adapter.

Combines:
1. UK Companies House Disqualified Officers API (when `COMPANIES_HOUSE_API_KEY` is set)
2. The Gazette UK public insolvency notices (when reachable as HTTP 200 JSON)
3. Google News UK RSS filtered for explicit financial-crime / insolvency risk terms
"""
from __future__ import annotations

import os
import urllib.parse
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from typing import Any

import httpx

from ._http import make_client, norm_search_name, normalise_officer_name, significant_tokens, strip_party_annotations

PROVIDER_NAME = "Public Adverse Media"
DEFAULT_CH_BASE = "https://api.companieshouse.gov.uk"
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
    "convict",
    "criminal",
    "fca fine",
    "enforcement",
    "embezzl",
    "tax evasion",
)


def _party_matches_text(party: str, text: str) -> bool:
    p_norm = norm_search_name(party, strip_legal_suffix=True)
    t_norm = norm_search_name(text, strip_legal_suffix=False)
    if not p_norm or not t_norm:
        return False
    if f" {p_norm} " in f" {t_norm} ":
        return True
    sig = significant_tokens(party)
    if len(sig) >= 2 and all(f" {tok} " in f" {t_norm} " for tok in sig):
        return True
    return False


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


def _check_gazette(party: str, transport: httpx.BaseTransport | None) -> tuple[bool, list[dict[str, str]]]:
    gazette_url = (os.getenv("CPA_GAZETTE_URL") or DEFAULT_GAZETTE_URL).strip()
    if not gazette_url:
        return False, []
    params = urllib.parse.urlencode({"text": f'"{party}"', "results-page-size": "5"})
    hits: list[dict[str, str]] = []
    try:
        with make_client(transport=transport, timeout=6.0, headers={"Accept": "application/json"}) as client:
            r = client.get(f"{gazette_url}?{params}")
            if r.status_code != 200 or "json" not in (r.headers.get("content-type") or "").lower():
                return False, []
            payload = r.json()
    except (httpx.HTTPError, ValueError):
        return False, []

    entries = payload.get("entry") if isinstance(payload, dict) else None
    if isinstance(entries, dict):
        entries = [entries]
    for entry in entries or []:
        title = str(entry.get("title") or "").strip()
        content = str(entry.get("content") or "").strip()
        if _party_matches_text(party, f"{title} {content}"):
            vid = str(entry.get("id") or "").strip()
            hits.append({
                "source": "The Gazette (Insolvency)",
                "title": title[:160] or f"Gazette notice for {party}",
                "url": vid if vid.startswith("http") else "",
            })
    return True, hits[:2]


def _check_news_rss(party: str, transport: httpx.BaseTransport | None) -> tuple[bool, list[dict[str, str]]]:
    rss_base = (os.getenv("CPA_ADVERSE_RSS_URL") or DEFAULT_NEWS_RSS_URL).strip()
    if not rss_base:
        return False, []
    query = (
        f'"{party}" (fraud OR "money laundering" OR bribery OR sanctions '
        f'OR disqualified OR "winding up" OR liquidation OR insolvency OR conviction)'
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

    for item in root.findall("./channel/item")[:10]:
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        low = title.lower()
        if _party_matches_text(party, title) and any(k in low for k in RISK_KEYWORDS):
            hits.append({
                "source": "Google News UK RSS",
                "title": title[:160],
                "url": link,
            })
    return True, hits[:3]


def lookup(party: str, *, transport: httpx.BaseTransport | None = None) -> dict[str, Any]:
    """Search public disqualification, insolvency, and news sources for `party`."""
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

    ok_gaz, gaz_hits = _check_gazette(clean, transport)
    if ok_gaz:
        sources_searched.append("The Gazette (Insolvency)")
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
        "hits": hits[:3],
        "provider": PROVIDER_NAME,
    }

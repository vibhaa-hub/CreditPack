"""Shared HTTP, cache-directory, and name/PSC normalisation helpers for external-adapters."""
from __future__ import annotations

import os
import re
import tempfile
import unicodedata
from pathlib import Path
from typing import Any

import httpx

USER_AGENT = "CreditPack-ExternalAdapters/1.0"
DEFAULT_TIMEOUT = 10.0

_TITLES = {
    "mr", "mrs", "ms", "miss", "mx", "dr", "prof", "professor", "sir", "dame",
    "lord", "lady", "rev", "reverend", "hon", "rt", "capt", "captain", "col", "major",
}
_HONORIFICS_SUFFIX = {"mbe", "obe", "cbe", "kbe", "dbe", "fca", "acca", "aca", "phd", "qc", "kc", "jp"}
_LEGAL_SUFFIX = re.compile(
    r"\b(public limited company|private limited company|limited liability partnership|"
    r"limited|ltd|plc|llp|inc|incorporated|corp|corporation|gmbh|s\.?a\.?|b\.?v\.?)\.?$",
    re.IGNORECASE,
)

COMPANY_TYPES = {
    "ltd": "Private limited company",
    "plc": "Public limited company",
    "llp": "Limited liability partnership",
    "private-unlimited": "Private unlimited company",
    "private-limited-guarant-nsc": "Private company limited by guarantee",
    "private-limited-guarant-nsc-limited-exemption": "Private company limited by guarantee",
    "scottish-partnership": "Scottish qualifying partnership",
    "royal-charter": "Royal Charter company",
    "uk-establishment": "UK establishment company",
    "oversea-company": "Overseas company",
}

PSC_SHARE_BANDS: list[tuple[str, str, float, float]] = [
    ("ownership-of-shares-75-to-100-percent", "75-100%", 75.0, 100.0),
    ("ownership-of-shares-50-to-75-percent", "50-75%", 50.0, 75.0),
    ("ownership-of-shares-25-to-50-percent", "25-50%", 25.0, 50.0),
    ("ownership-of-shares-more-than-25-percent", ">25%", 25.01, 100.0),
]


def http_timeout() -> float:
    raw = (os.getenv("CPA_EXTERNAL_HTTP_TIMEOUT") or "").strip()
    try:
        val = float(raw)
        return val if val > 0 else DEFAULT_TIMEOUT
    except ValueError:
        return DEFAULT_TIMEOUT


def make_client(transport: httpx.BaseTransport | None = None, timeout: float | None = None,
                auth: tuple[str, str] | None = None, headers: dict[str, str] | None = None) -> httpx.Client:
    merged_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    return httpx.Client(
        transport=transport,
        timeout=timeout if timeout is not None else http_timeout(),
        follow_redirects=True,
        auth=auth,
        headers=merged_headers,
    )


def cache_dir(preferred: Path | str | None = None) -> Path:
    """Return a writable directory shared by single-process and Docker runs.
    Defaults to `<cpa_agents>/.adk/cache` (or `CPA_CACHE_DIR`), falling back to `<tempdir>/cpa_cache`
    when the primary location is read-only."""
    env_dir = (os.getenv("CPA_CACHE_DIR") or "").strip()
    primary = Path(preferred) if preferred is not None else (
        Path(env_dir) if env_dir else Path(__file__).resolve().parents[3] / ".adk" / "cache"
    )
    for candidate in (primary, Path(tempfile.gettempdir()) / "cpa_cache"):
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            probe = candidate / f".probe_{os.getpid()}"
            probe.write_bytes(b"ok")
            probe.unlink(missing_ok=True)
            return candidate
        except OSError:
            continue
    return Path(tempfile.gettempdir())


def _smart_title_token(tok: str) -> str:
    if not tok:
        return tok
    if not tok.isupper():
        return tok
    if "'" in tok:
        parts = tok.split("'")
        return "'".join(p.capitalize() for p in parts)
    if "-" in tok:
        parts = tok.split("-")
        return "-".join(p.capitalize() for p in parts)
    if tok.startswith("MC") and len(tok) > 2:
        return "Mc" + tok[2:].capitalize()
    return tok.capitalize()


def _clean_person_tokens(parts: list[str], *, strip_titles: bool = True) -> list[str]:
    cleaned: list[str] = []
    for raw in parts:
        for tok in raw.replace(".", " ").split():
            low = tok.strip(",;:()").lower()
            if not low:
                continue
            if strip_titles and not cleaned and low in _TITLES:
                continue
            if strip_titles and low in _HONORIFICS_SUFFIX:
                continue
            cleaned.append(_smart_title_token(tok.strip(",;:()")))
    while strip_titles and cleaned and cleaned[0].lower() in _TITLES:
        cleaned.pop(0)
    return cleaned


def normalise_officer_name(raw: str, *, corporate: bool = False) -> str:
    """Convert Companies House officer/PSC names (`'SMITH, Jane Mary'` -> `'Jane Mary Smith'`),
    leaving corporate entity names in their natural order."""
    s = re.sub(r"\s+", " ", (raw or "").strip())
    if not s:
        return ""
    if corporate or "," not in s:
        if not corporate:
            toks = _clean_person_tokens([s], strip_titles=True)
            return " ".join(toks) if toks else s
        return s
    segments = [seg.strip() for seg in s.split(",") if seg.strip()]
    if len(segments) >= 2:
        surname = segments[0]
        forenames = segments[1]
        fore_toks = _clean_person_tokens([forenames], strip_titles=True)
        sur_toks = _clean_person_tokens([surname], strip_titles=False)
        combined = fore_toks + sur_toks
        if combined:
            return " ".join(combined)
    return s


def parse_psc_ownership(natures_of_control: list[str] | None) -> dict[str, Any]:
    """Extract structured share-ownership band metadata from Companies House PSC slugs."""
    natures = [str(n).strip().lower() for n in (natures_of_control or []) if n]
    for slug_prefix, label, pct_min, pct_max in PSC_SHARE_BANDS:
        if any(n == slug_prefix or n.startswith(slug_prefix + "-") for n in natures):
            return {
                "ownership_band": label,
                "pct_min": pct_min,
                "pct_max": pct_max,
            }
    if natures:
        return {
            "ownership_band": "significant-control",
            "pct_min": None,
            "pct_max": None,
        }
    return {"ownership_band": None, "pct_min": None, "pct_max": None}


_ANNOTATION_PARENS = re.compile(
    r"\s*\((?:[^)]*\b(?:registered|registration|reg\.?\s*no|company\s*no|number|"
    r"director|shareholder|ubo|beneficial|individual|corporate)\b[^)]*|"
    r"\s*(?:[a-z]{2})?\d{6,8}\s*|[^)]*\d+(?:\.\d+)?%\s*)\)",
    re.IGNORECASE,
)


def strip_party_annotations(text: str) -> str:
    """Remove parenthetical role/registration annotations like `(registered number 01234567)` or
    `(Director, 100%)` that agents sometimes append to party names."""
    cleaned = _ANNOTATION_PARENS.sub(" ", text or "")
    return re.sub(r"\s+", " ", cleaned).strip()


def fold_ascii(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def norm_search_name(text: str, *, strip_legal_suffix: bool = True) -> str:
    """Normalise a person or company name for deterministic screening comparison."""
    s = fold_ascii(strip_party_annotations(text)).lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[^\w\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if strip_legal_suffix and s:
        s = _LEGAL_SUFFIX.sub("", s).strip()
        s = re.sub(r"\s+", " ", s).strip()
    return s


_STOP_TOKENS = {
    "the", "and", "of", "for", "limited", "ltd", "plc", "llp", "inc", "corp",
    "company", "co", "holdings", "group", "uk", "mr", "mrs", "ms", "dr", "sir",
}


def significant_tokens(text: str) -> list[str]:
    norm = norm_search_name(text, strip_legal_suffix=True)
    return [t for t in norm.split() if len(t) >= 2 and t not in _STOP_TOKENS]

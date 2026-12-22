"""external-adapters LDU (CAP-03/04/11, design D8): every call to an external data source goes
through here, with a per-provider rate limit. Delegates each provider to `providers/*` across both
single-process (`start.ps1`) and distributed (`docker compose`) modes.

Screening (sanctions, adverse media) is requested with the party's identity: its name with date of
birth, nationality, type and company number where known (party-identity spec). Providers search by
name; `screen()` then drops any match whose listed date of birth differs from the party's, and
records which identifiers were sent and what the match rested on.

  CPA_ADAPTER_<PROVIDER>_RATE   requests per second for one provider (defaults in DEFAULT_RATES).
                                Requests over the limit wait for a token instead of reaching the provider."""
import asyncio
import importlib
import inspect
import os
import threading
import time

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from ..config import distributed
from .providers import adverse_media as _adverse_media
from .providers import companies_house as _companies_house
from .providers import credit_reference as _credit_reference
from .providers import uk_sanctions as _uk_sanctions


# ---------- live providers ----------
def companies_house(registered_number: str, scopes=None) -> dict:
    if scopes:
        return _companies_house.refresh_lists(registered_number, scopes)
    return _companies_house.lookup(registered_number)


def sanctions(party: str, identity: dict | None = None) -> dict:
    return _uk_sanctions.lookup(party, identity=identity)


def adverse_media(party: str, registered_number: str = "", identity: dict | None = None) -> dict:
    base = _adverse_media.lookup(party, registered_number=registered_number)
    aliases = [str(a).strip() for a in ((identity or {}).get("aliases") or []) if a and str(a).strip()]
    extra_names = [a for a in aliases if a.lower() != (party or "").strip().lower()]
    if not extra_names or base.get("result") == "unavailable":
        return base
    hits = list(base.get("hits") or [])
    seen = {(h.get("source"), h.get("url") or h.get("title")) for h in hits}
    sources = list(base.get("sources_searched") or [])
    for alias in extra_names[:2]:
        sub = _adverse_media.lookup(alias, registered_number="")
        for s in sub.get("sources_searched") or []:
            if s not in sources:
                sources.append(s)
        for h in sub.get("hits") or []:
            k = (h.get("source"), h.get("url") or h.get("title"))
            if k not in seen:
                seen.add(k)
                hits.append(h)
    return {
        **base,
        "result": "potential_match" if hits else "clear",
        "sources_searched": sources,
        "hits": hits[:6],
    }


# ---------- party identity around screening providers ----------
SCREENING = ("sanctions", "adverse_media")


def _identity(party) -> dict:
    """Screening input: the party's name with its identifiers (a bare string is a name only)."""
    return {"name": party} if isinstance(party, str) else dict(party or {})


def _accepts_identity(fn) -> bool:
    try:
        params = inspect.signature(fn).parameters
        return "identity" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    except (TypeError, ValueError):
        return False


def screen(fn, params: dict) -> dict:
    """Call a screening provider with the party's identity, filter by entity/individual type, and
    judge matches by date of birth across YYYY-MM-DD / YYYY-MM / YYYY precision. A match whose
    listed date(s) of birth all conflict with the party's DOB is another person; with no DOB on
    either side, the name match stands and a person must disposition it."""
    who = _identity(params.get("party"))
    sent = sorted(k for k, v in who.items() if v)
    call_kwargs = {k: v for k, v in params.items() if k != "party"}
    call_kwargs["party"] = who.get("name") or ""
    if _accepts_identity(fn):
        call_kwargs["identity"] = who
    r = dict(fn(**call_kwargs))
    key = "matches" if "matches" in r else "hits"
    found = list(r.get(key) or [])
    dob = who.get("dob")
    ind = who["individual"] if "individual" in who and who["individual"] is not None else None

    if r.get("dob_excluded"):
        return {k: v for k, v in {**r, key: [], "result": "clear", "matched_on": ["name", "dob differs"],
                                  "identifiers_sent": sent}.items() if k != "dob_excluded"}
    if r.get("result") in ("clear", "unavailable"):
        return {**r, "matched_on": [], "identifiers_sent": sent}

    if ind is not None and any(m.get("entity_type") for m in found):
        found = [m for m in found if not _uk_sanctions.type_conflicts(ind, m.get("entity_type"))]
        if not found:
            return {**r, key: [], "result": "clear", "matched_on": [], "identifiers_sent": sent}

    def _m_dobs(m: dict) -> list[str]:
        return list(m.get("dobs") or ([m["dob"]] if m.get("dob") else []))

    if dob and any(_m_dobs(m) for m in found):
        same = [m for m in found if not _uk_sanctions.dobs_conflict(dob, _m_dobs(m))]
        if not same:
            return {**r, key: [], "result": "clear", "matched_on": ["name", "dob differs"], "identifiers_sent": sent}
        on = ["name", "dob"] if any(_m_dobs(m) for m in same) else ["name"]
        return {**r, key: same, "matched_on": on, "identifiers_sent": sent}
    return {**r, key: found, "matched_on": ["name"], "identifiers_sent": sent}


def _call(provs: dict, provider: str, params: dict) -> dict:
    fn = provs[provider]
    # Custom providers with the original interface still perform their own full lookup.
    if provider in ("companies_house", "credit_reference") and fn is not LIVE_PROVIDERS[provider]:
        signature = inspect.signature(fn).parameters
        if not any(p.kind == inspect.Parameter.VAR_KEYWORD for p in signature.values()):
            params = {k: v for k, v in params.items() if k in signature}
    return screen(fn, params) if provider in SCREENING else fn(**params)


def credit_reference(registered_number: str, registry=None) -> dict:
    return _credit_reference.lookup(registered_number, registry=registry)


LIVE_PROVIDERS = {
    "companies_house": companies_house,
    "sanctions": sanctions,
    "adverse_media": adverse_media,
    "credit_reference": credit_reference,
}
PROVIDERS = dict(LIVE_PROVIDERS)

DEFAULT_RATES = {
    "companies_house": 2.0,
    "sanctions": 10.0,
    "adverse_media": 2.0,
    "credit_reference": 2.0,
}


# ---------- per-provider rate limit ----------
class TokenBucket:
    """`rate` tokens per second, up to `burst` saved. `reserve()` takes a token and returns how long
    the caller must wait before using it (0 when one was available)."""

    def __init__(self, rate: float, burst: float | None = None, clock=time.monotonic):
        self.rate, self.burst, self.clock = rate, burst or max(1.0, rate), clock
        self.tokens, self.at = self.burst, clock()
        self.lock = threading.Lock()
        self.waited = 0

    def reserve(self) -> float:
        with self.lock:
            now = self.clock()
            self.tokens = min(self.burst, self.tokens + (now - self.at) * self.rate)
            self.at = now
            self.tokens -= 1
            wait = 0.0 if self.tokens >= 0 else -self.tokens / self.rate
            if wait:
                self.waited += 1
            return wait

    def acquire(self):
        w = self.reserve()
        if w:
            time.sleep(w)

    async def acquire_async(self):
        w = self.reserve()
        if w:
            await asyncio.sleep(w)


BUCKETS: dict[str, TokenBucket] = {}


def bucket(provider: str) -> TokenBucket:
    if provider not in BUCKETS:
        default_rate = DEFAULT_RATES.get(provider, 10.0)
        BUCKETS[provider] = TokenBucket(float(os.getenv(f"CPA_ADAPTER_{provider.upper()}_RATE", str(default_rate))))
    return BUCKETS[provider]


def _active_providers() -> dict:
    spec = (os.getenv("CPA_ADAPTERS_FACTORY") or "").strip()
    if not spec:
        return PROVIDERS
    mod_name, attr = spec.split(":", 1)
    mod = importlib.import_module(mod_name)
    fn = getattr(mod, attr[:-2]) if attr.endswith("()") else getattr(mod, attr)
    return fn() if attr.endswith("()") else fn


def _check(provider: str):
    if provider not in _active_providers():
        raise KeyError(f"unknown provider {provider}")


# ---------- client ----------
def lookup(provider: str, **params) -> dict:
    """Client: one external lookup through the external-adapters LDU."""
    provs = _active_providers()
    if provider not in provs:
        raise KeyError(f"unknown provider {provider}")
    if not distributed():
        bucket(provider).acquire()
        return _call(provs, provider, params)
    from . import client
    r = client("external-adapters").post(f"/lookup/{provider}", json=params)
    r.raise_for_status()
    return r.json()


def create_service() -> FastAPI:
    app = FastAPI(title="external-adapters")

    @app.get("/health")
    def health():
        return {"ldu": "external-adapters", "ok": True, "providers": sorted(_active_providers())}

    @app.post("/lookup/{provider}")
    async def lookup_endpoint(provider: str, params: dict):
        provs = _active_providers()
        if provider not in provs:
            return JSONResponse({"error": f"unknown provider {provider}"}, status_code=404)
        await bucket(provider).acquire_async()
        return _call(provs, provider, params)

    return app

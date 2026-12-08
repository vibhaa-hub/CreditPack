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
def companies_house(registered_number: str) -> dict:
    return _companies_house.lookup(registered_number)


def sanctions(party: str) -> dict:
    return _uk_sanctions.lookup(party)


def adverse_media(party: str, registered_number: str = "") -> dict:
    return _adverse_media.lookup(party, registered_number=registered_number)


# ---------- party identity around screening providers ----------
SCREENING = ("sanctions", "adverse_media")


def _identity(party) -> dict:
    """Screening input: the party's name with its identifiers (a bare string is a name only)."""
    return {"name": party} if isinstance(party, str) else dict(party or {})


def screen(fn, params: dict) -> dict:
    """Call a screening provider with the party's name, then judge its matches by date of birth. A
    match whose listed date of birth (YYYY-MM) differs from the party's is another person; with no
    date of birth on either side, the name match stands and a person must disposition it."""
    who = _identity(params.get("party"))
    sent = sorted(k for k, v in who.items() if v)
    r = dict(fn(**{**params, "party": who.get("name") or ""}))
    key = "matches" if "matches" in r else "hits"
    found, dob = r.get(key) or [], who.get("dob")
    if r.get("result") in ("clear", "unavailable"):
        return {**r, "matched_on": [], "identifiers_sent": sent}
    if dob and any(m.get("dob") for m in found):
        same = [m for m in found if not m.get("dob") or str(m["dob"])[:7] == str(dob)[:7]]
        if not same:
            return {**r, key: [], "result": "clear", "matched_on": ["name", "dob differs"], "identifiers_sent": sent}
        on = ["name", "dob"] if any(m.get("dob") for m in same) else ["name"]
        return {**r, key: same, "matched_on": on, "identifiers_sent": sent}
    return {**r, "matched_on": ["name"], "identifiers_sent": sent}


def _call(provs: dict, provider: str, params: dict) -> dict:
    fn = provs[provider]
    return screen(fn, params) if provider in SCREENING else fn(**params)


def credit_reference(registered_number: str) -> dict:
    return _credit_reference.lookup(registered_number)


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

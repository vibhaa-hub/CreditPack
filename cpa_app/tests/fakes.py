"""A scripted model so the agent mesh can be tested without a real LLM. Each agent gets its own
script: a list of (tool_name, args) calls issued one per model turn, then a final text answer."""
from typing import AsyncGenerator

from google.adk.models import BaseLlm, LlmResponse
from google.genai import types


class ScriptedLlm(BaseLlm):
    model: str = "scripted"
    calls: list = []
    final: str = "done"
    seen_instructions: list = []

    async def generate_content_async(self, llm_request, stream=False) -> AsyncGenerator[LlmResponse, None]:
        si = getattr(llm_request.config, "system_instruction", None)
        self.seen_instructions.append(si if isinstance(si, str) else str(si))
        step = sum(1 for c in llm_request.contents or [] for p in c.parts or []
                   if getattr(p, "function_response", None))
        if step < len(self.calls):
            name, args = self.calls[step]
            part = types.Part(function_call=types.FunctionCall(name=name, args=args))
        else:
            part = types.Part(text=self.final)
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def factory(scripts: dict):
    """build(llm=factory(scripts)): agents without a script just answer 'done'."""
    made = {}

    def make(name):
        made[name] = ScriptedLlm(calls=list(scripts.get(name, [])), final=f"{name} done", seen_instructions=[])
        return made[name]
    make.made = made
    return make


def scripted_mesh():
    """The `llm` for a separately started LDU process in tests (CPA_LLM_FACTORY=fakes:scripted_mesh())."""
    from test_mesh import SCRIPTS
    return factory(SCRIPTS)


_TEST_COMPANIES = {
    "01234567": {
        "entity": {
            "name": "ACME MOTORS LIMITED",
            "registered_number": "01234567",
            "registered_address": "1 Forecourt Way, Coventry CV1 1AA",
            "legal_form": "Private limited company",
        },
        "directors": ["A. Director"],
        "officers": [{"name": "A. Director", "officer_id": "CH-OF-1001", "dob": "1975-06", "role": "director",
                      "nationality": "British"}],
        "shareholders": [{"name": "A. Director", "officer_id": "CH-OF-1001", "dob": "1975-06", "pct": 100,
                          "ownership_band": "75-100%", "pct_min": 75.0, "pct_max": 100.0}],
        "status": "active",
    }
}

_TEST_CREDIT = {
    "01234567": {
        "provider": "UK Public Registry Indicators (Companies House / The Gazette)",
        "basis": "public_registry_proxy",
        "registered_number": "01234567",
        "company_status": "active",
        "risk_band": "low_public_risk",
        "accounts_overdue": False,
        "confirmation_statement_overdue": False,
        "charges_total": 1,
        "charges_outstanding": 1,
        "has_insolvency_history": False,
        "insolvency_cases": 0,
        "gazette_insolvency_notices": 0,
        "as_at": "2026-11-01",
    }
}


def offline_providers() -> dict:
    """Deterministic offline external-adapter providers for pytest (single-process & distributed)."""
    import copy

    def ch(registered_number: str) -> dict:
        rec = _TEST_COMPANIES.get((registered_number or "").strip())
        return {"record": copy.deepcopy(rec), "provider": "Companies House"}

    def sanc(party: str) -> dict:
        hit = (party or "").strip().upper() == "HIT TEST PERSON"
        matches = [{"unique_id": "TEST0001", "matched_name": "HIT TEST PERSON", "primary_name": "HIT TEST PERSON",
                    "name_type": "Primary Name", "regime": "UK Sanctions Test Fixture", "score": 1.0,
                    "dob": "1971-03"}] if hit else []
        return {
            "result": "potential_match" if hit else "clear",
            "list_version": "UKSL-2026-11-01",
            "matches": matches,
            "provider": "UK Sanctions List (FCDO/OFSI)",
        }

    def media(party: str, registered_number: str = "") -> dict:
        hit = (party or "").strip().upper() == "HIT TEST PERSON"
        hits = [{"source": "Google News UK RSS", "title": "Hit Test Person fraud investigation",
                 "url": "https://example.test/hit"}] if hit else []
        return {
            "result": "potential_match" if hit else "clear",
            "sources_searched": ["Companies House Disqualified Officers", "Google News UK RSS"],
            "hits": hits,
            "provider": "Public Adverse Media",
        }

    def credit(registered_number: str) -> dict:
        rec = _TEST_CREDIT.get((registered_number or "").strip())
        return {
            "record": copy.deepcopy(rec),
            "provider": "UK Public Registry Indicators (Companies House / The Gazette)",
        }

    return {
        "companies_house": ch,
        "sanctions": sanc,
        "adverse_media": media,
        "credit_reference": credit,
    }

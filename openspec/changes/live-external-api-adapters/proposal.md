# Proposal

## Why

Today all four external verification lookups (`companies_house`, `sanctions`, `adverse_media`, `credit_reference`) inside the `external-adapters` LDU read static, fictional JSON files (`cpa_agents/stubs/companies_house.json` and `cpa_agents/stubs/screening.json`) that recognise only one fake company (`01234567`) and one fake name (`HIT TEST PERSON`). Replacing those runtime stubs with live, zero-cost authoritative UK public data sources lets the workbench verify real UK motor dealers and their directors/owners from a bank's perspective — without paid API keys and without breaking any existing workflow, UI tab, Docker service, or offline test.

## What Changes

- Replace the stub implementations in `cpa_agents/ldu/services/adapters.py` with modular live provider adapters under `cpa_agents/ldu/services/providers/`, keeping `external-adapters` as the single rate-limited gateway for both single-process (`start.ps1`) and distributed (`docker compose`) modes:
  - **`companies_house`**: Live UK Companies House Public Data API client (`/company/{number}`, `/officers`, `/persons-with-significant-control`, `/charges`, `/insolvency`) using a free REST API key (`COMPANIES_HOUSE_API_KEY`). Normalises `"SURNAME, Forenames"` officer names, maps active PSC ownership, and safely returns `unavailable` (`REQ-092`) when the key is unset, the company is unknown, or the API is unreachable.
  - **`sanctions`**: Live UK Sanctions List (merged OFSI + FCDO designations) adapter that downloads GOV.UK's `UK-Sanctions-List.xml` (no API key required), caches a compact normalized index in `cpa_agents/.adk/cache/` (24-hour refresh, thread-safe), screens entities and individuals against primary names and aliases, and returns `clear` or `potential_match` with the official `list_version` date and matched target details.
  - **`adverse_media`**: Zero-cost public adverse-media and regulatory risk adapter combining Companies House Disqualified Officers, *The Gazette* UK public insolvency/winding-up notices, and risk-keyword news RSS searches; any adverse signal returns `potential_match` with source URLs/snippets for human Financial Crime Analyst disposition (`DT-3`).
  - **`credit_reference`**: Zero-cost **Public Registry Credit Check** (`public_proxy` default, `unavailable` optional via `CPA_CREDIT_REFERENCE_MODE`) combining Companies House charges, insolvency history, and overdue accounts/confirmation-statement flags with *The Gazette* winding-up notices, clearly attributed as public registry indicators rather than a commercial Experian/Equifax score (while preserving the exact adapter contract for future bureau onboarding).
- Remove runtime stub files `cpa_agents/stubs/companies_house.json` and `cpa_agents/stubs/screening.json`, and remove hardcoded `"Companies House (STUB)"` / `"STUB"` strings in `cpa_agents/tools/entity.py` and `cpa_agents/tools/diligence.py`.
- Persist `list_version` in check records written by `record_check_result` so sanctions screening audit records retain the exact UK Sanctions List version date.
- Move deterministic offline test fixtures into `tests/` (`conftest.py`) so all existing unit, mesh, and LDU tests remain fast, deterministic, and 100% offline.
- Add a third sample case (`samples/03-vertu-motors-live-demo`, using real active UK motor dealer group `Vertu Motors plc`, company number `05984855`) alongside the existing two fictional sample cases so live external verification can be exercised in one click from the workbench.

## Capabilities

### New Capabilities
- `external-data-verification`: Live verification of dealer entities and connected parties against free UK public data sources (Companies House Public Data API, GOV.UK UK Sanctions List XML with cached indexing, public adverse-media/disqualification/Gazette sources, and public-registry credit-health indicators), including safe `unavailable` fallback when unconfigured or unreachable.

### Modified Capabilities
- `evidence-assembly`: Remove the `External sources are stubbed` requirement, record authentic provider names from `external-adapters` instead of `"Companies House (STUB)"`, normalise Companies House officer/PSC records for `Registry comparison`, and support the public-registry credit check (and `unavailable` fallback) under `Credit reference needs consent`.
- `deployable-units`: Update `External data behind one LDU` so `external-adapters` enforces per-provider rate limits and returns authentic provider provenance instead of `STUB` labels.
- `due-diligence-screening`: Update `Check results need evidence` so recorded sanctions checks retain the screening `list_version` and matched hit reference details.

## Impact

- **Code:**
  - new: `cpa_agents/ldu/services/providers/` (`__init__.py`, `companies_house.py`, `uk_sanctions.py`, `adverse_media.py`, `credit_reference.py`)
  - changed: `cpa_agents/ldu/services/adapters.py`, `cpa_agents/tools/entity.py`, `cpa_agents/tools/diligence.py`, `cpa_agents/tools/bureau.py`, `cpa_agents/tools/__init__.py`
  - removed: `cpa_agents/stubs/companies_house.json`, `cpa_agents/stubs/screening.json`
  - samples & tests: new `samples/03-vertu-motors-live-demo/`, updated `tests/conftest.py`, `tests/test_ldu_adapters.py`, `tests/test_tools.py`, plus new unit tests for live provider parsing and error handling
- **Dependencies:** None added (`httpx` and Python standard library `xml.etree.ElementTree`, `difflib`, `unicodedata` are already present).
- **Configuration & Docker:** Optional free environment variables (`COMPANIES_HOUSE_API_KEY`, `UK_SANCTIONS_URL`, `UK_SANCTIONS_REFRESH_HOURS`, `CPA_CREDIT_REFERENCE_MODE`) added to `.env.example` and forwarded to `external-adapters` in `docker-compose.yml`. Cache stored in writable `cpa_agents/.adk/cache/` (with `/tmp` fallback) for non-root Docker containers.
- **Compatibility:** Agent mesh graph, LDU manifest (`manifest.yaml`), tool allow-lists, human gates, React workbench UI, and pack SHA-256 hashing remain unchanged.

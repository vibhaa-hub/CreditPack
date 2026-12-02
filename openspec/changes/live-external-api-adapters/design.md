# Design

## Context

See `proposal.md` — Why for motivation. Today every external lookup already passes through one gateway (`cpa_agents/ldu/services/adapters.py`, hosting the `external-adapters` LDU in distributed mode or running in-process in `start.ps1`), with per-provider `TokenBucket` rate limiting and strict AST import boundaries enforced by `tests/test_ldu_boundaries.py` (`tools/*.py` can import `cpa_agents.ldu`, never sibling tool modules).

Three codebase constraints shape how live providers must be added without breaking the existing application:
1. **Docker container permissions:** `Dockerfile` runs as non-root user `cpa` (`uid 10001`), where `/app` is read-only except `/app/cpa_agents/.adk` (and `/tmp`).
2. **Existing test suite & scripted mesh runs:** 40 test modules (`test_mesh.py`, `test_ldu_inprocess.py`, `test_ldu_distributed.py`, `test_tools.py`, `test_ldu_adapters.py`) rely on deterministic responses for company `01234567` (`ACME MOTORS LIMITED`, director `A. Director` 100%) and `HIT TEST PERSON` without internet access.
3. **Downstream state & UI contracts:** `workbench/frontend/src/components/tabs.tsx`, `rules/gate.py`, `rules/registry.py`, and `store/pack.py` (deterministic SHA-256 pack serialisation) require pure JSON-serialisable dicts with unchanged top-level state keys.

## Goals / Non-Goals

**Goals:**
- Implement zero-cost live UK verification providers behind `external-adapters` using only dependencies already in `requirements.txt` (`httpx` and the Python standard library).
- Remove `cpa_agents/stubs/*.json` and hardcoded `"STUB"` strings from production code while keeping the entire `pytest` suite 100% offline, deterministic, and green.
- Guarantee graceful `unavailable` degradation (`DT-3` / `REQ-092`) whenever an API key is blank, an upstream endpoint times out, or a company number is not found.

**Non-Goals:**
- Paid commercial bureau integrations (Experian/Equifax B2B APIs) or paid screening platforms (World-Check, Dow Jones, ComplyAdvantage).
- Enabling `fca_regulatory` checks (`policy.yaml` intentionally keeps `fca_regulatory_scope: null` under `OQ-01`, which existing tests enforce).
- Changing agent prompts/skills, the workflow graph, LDU manifest structure, database schema, or React UI components.

## Decisions

### D1. Modular provider package inside `cpa_agents/ldu/services/providers/`
Each provider lives in its own module under `cpa_agents/ldu/services/providers/` (`companies_house.py`, `uk_sanctions.py`, `adverse_media.py`, `credit_reference.py`, plus shared HTTP/normalisation helpers in `_http.py`), while `adapters.py` keeps `PROVIDERS`, `TokenBucket`, `lookup()`, and `create_service()` unchanged.
- *Rationale:* Keeps `adapters.py` small, satisfies `tests/test_ldu_boundaries.py` (everything stays under `cpa_agents.ldu`), preserves `/health` (`providers == ["adverse_media", "companies_house", "credit_reference", "sanctions"]`), and works identically in single-process and `docker compose` modes.
- *Alternative considered:* Calling external APIs directly inside `tools/entity.py`, `tools/diligence.py`, and `tools/bureau.py` — rejected because it bypasses the `external-adapters` LDU boundary and per-provider rate limiting in distributed mode.

### D2. Companies House normalisation (`SURNAME, Forenames` and PSC ownership)
`providers/companies_house.py` authenticates with HTTP Basic Auth (`(COMPANIES_HOUSE_API_KEY, "")`) against `https://api.companieshouse.gov.uk` (10s timeout, short in-memory TTL cache per company number so entity lookup and public-credit lookup reuse one fetch within a run):
- Calls `/company/{num}`, `/company/{num}/officers`, `/company/{num}/persons-with-significant-control`, `/company/{num}/charges`, and `/company/{num}/insolvency` (`404` on insolvency/charges means none recorded, whereas `404` on `/company/{num}` returns `record=None` -> `unavailable`).
- Flips Companies House officer names (`"SMITH, Jane Mary"` -> `"Jane Mary Smith"`, stripping titles like `Dr`/`Mr`/`Sir` only when present as prefixes) and filters to active `director` roles (`resigned_on` absent).
- Maps active PSC entries (`ceased_on` absent) into `shareholders: [{"name": ..., "pct": ..., "natures_of_control": [...]}]`. Because `rules/registry.py` (`compare_people`) compares **names** on the registry side while `reconcile_ownership` (`BR-D10`) sums percentages on the **dealer-supplied** side, PSC bands (`25-to-50`, `50-to-75`, `75-to-100`) integrate cleanly without breaking `BR-D10` arithmetic.
- If `COMPANIES_HOUSE_API_KEY` is unset or blank, returns `{"record": None, "provider": "Companies House", "reason": "api_key_unconfigured"}` without making a network call, which `tools/entity.py` maps to `status: "unavailable"`.

### D3. Stream-parsed, SQLite-indexed UK Sanctions List (`UK-Sanctions-List.xml`) shared across host and Docker
The standalone OFSI Consolidated List was merged into the single GOV.UK **UK Sanctions List** (`https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml`, ~22 MB, no API key).
- *Decision:* `providers/uk_sanctions.py` streams the XML once per `UK_SANCTIONS_REFRESH_HOURS` (default `24`) through `xml.etree.ElementTree.XMLPullParser` (clearing each `<Designation>` element immediately so raw XML is never kept on disk or in memory), and writes a compact indexed SQLite database (`uk_sanctions.sqlite3`, ~1.5–2.5 MB: `meta`, `targets`, and indexed `target_names` from `Name1..Name6`) into `CPA_CACHE_DIR` (default `cpa_agents/.adk/cache`, falling back to `/tmp/cpa_cache` if unwritable).
- `docker-compose.yml` bind-mounts `./cpa_agents/.adk/cache:/app/cpa_agents/.adk/cache` into `external-adapters`, so `start.ps1` and the Docker stack share the exact same `uk_sanctions.sqlite3` file and `list_version` with zero duplicate downloads or storage.
- Screening queries SQLite B-tree indexes (`norm_name` and `first_token`) and returns at most the top 3 matching target summaries (~200 bytes), keeping LLM context minimal. A `threading.Lock` plus atomic file swap prevents concurrent download collisions.
- If download fails and a stale SQLite cache exists, the stale cache is used with its real `list_version` date (so `DT-5` staleness rules can evaluate it); if no cache exists at all, returns `result: "unavailable"`.
- *Alternative considered:* Querying the web search UI or re-parsing raw XML per call — rejected due to latency, memory spikes, and fragility.

### D4. Multi-source zero-cost Adverse Media adapter
`providers/adverse_media.py` combines three keyless/free public sources:
1. **Companies House Disqualified Officers** (`/search/disqualified-officers?q={party}`, when `COMPANIES_HOUSE_API_KEY` is set) — catches legally disqualified directors.
2. **The Gazette** (`https://www.thegazette.co.uk/all-notices/notice/data.json?text={party}` / Atom feed) — catches official UK winding-up petitions, liquidations, and administrations.
3. **Google News RSS** (`https://news.google.com/rss/search?q="{party}"+(fraud+OR+"money+laundering"+OR+insolvency+OR+sanctions+OR+conviction)&hl=en-GB&gl=GB&ceid=GB:en`) — catches public adverse press mentioning the exact party name alongside financial-crime/insolvency terms.
- Any hit across the reachable sources returns `result: "potential_match"`, `sources_searched: [...]`, and `hits: [{"source": ..., "title": ..., "url": ...}]` (formatted into `evidence_ref` by `tools/diligence.py` so the Financial Crime Analyst sees the exact link/title in the **Checks** tab). If *every* source errors/times out, returns `result: "unavailable"`.

### D5. Zero-cost Public Registry Credit Check (`public_proxy` default)
Because Experian and Equifax require paid commercial contracts:
- `CPA_CREDIT_REFERENCE_MODE` defaults to `public_proxy` (and also supports `unavailable`).
- In `public_proxy` mode, `providers/credit_reference.py` combines the dealer's Companies House profile/charges/insolvency data and *The Gazette* insolvency notices to return a structured record:
  - `provider`: `"UK Public Registry Indicators (Companies House / The Gazette)"`
  - `company_status`, `accounts_overdue`, `confirmation_statement_overdue`, `charges_total`, `charges_outstanding`, `has_insolvency_history`, `gazette_insolvency_notices`, `risk_band` (`"low_public_risk"` / `"elevated_public_risk"` / `"adverse_public_notice"`), and `as_at`.
- If `CPA_CREDIT_REFERENCE_MODE=unavailable` or Companies House data cannot be retrieved for that number, returns `record=None` (`status: "unavailable"` in `tools/bureau.py`, prompting manual upload under `REQ-092`).

### D6. Offline test isolation without runtime stub files
- Delete `cpa_agents/stubs/companies_house.json` and `cpa_agents/stubs/screening.json`.
- Allow overriding providers in `adapters.PROVIDERS` (or via a clean `adapters.use_providers(...)` / monkeypatch helper) and register an `autouse=True` pytest fixture in `tests/conftest.py` providing deterministic in-memory fixtures for `"01234567"` and `"HIT TEST PERSON"`.
- Dedicated adapter unit tests (`tests/test_providers_live.py`) bypass the autouse fixture for individual provider functions and test real parsing, name normalisation, XML indexing, error handling, and rate limits against mocked `httpx.MockTransport` responses — zero live internet traffic in `pytest`.

### D7. Sample cases: keep fictional demos + add `03-vertu-motors-live-demo`
- Keep `samples/01-acme-motors-increase` and `samples/02-brightway-cars-new-dealer` untouched.
- Add `samples/03-vertu-motors-live-demo` referencing real active UK motor retail group **Vertu Motors plc** (`05984855`) with clearly marked illustrative request/financial documents and consent on file, so users with a free `COMPANIES_HOUSE_API_KEY` can test live registry, UK Sanctions List, adverse media, and public credit indicators in one click from **New case**.

## Risks / Trade-offs

- **[Companies House API rate limit: 600 req / 5 min]** → Default `CPA_ADAPTER_COMPANIES_HOUSE_RATE` set to `2` req/s in `adapters.py`, plus per-company short-TTL caching (5 minutes) so `companies_house` and `credit_reference` share one upstream fetch during a case run.
- **[PSC bands omit <25% minority shareholders]** → By design in UK law, Companies House PSC endpoints list >25% beneficial owners; any <25% shareholder supplied on a dealer form surfaces as an unresolved discrepancy in the **Evidence** tab for the Account Manager to verify against the Confirmation Statement (`BR-D01`), rather than being silently ignored.
- **[Public news RSS noise on common names]** → Require exact quoted party phrase plus explicit risk terms in the query and verify the party name appears in the returned headline before flagging `potential_match`; every hit goes to human disposition and never halts a case automatically (`potential_match`, never `confirmed_match`).
- **[First sanctions check waits ~2–5s while downloading `UK-Sanctions-List.xml`]** → Stream-parsed once into a small JSON index in `cpa_agents/.adk/cache/` and reused from memory/disk for 24 hours across runs and restarts.

## Migration Plan

1. Implement `cpa_agents/ldu/services/providers/`, update `adapters.py` and tool wrappers, and delete `cpa_agents/stubs/`.
2. Add optional env vars to `.env.example` and `docker-compose.yml` (`external-adapters` service). Existing `.env` files continue to work without edits (if `COMPANIES_HOUSE_API_KEY` is not yet set, registry/credit lookups safely return `unavailable` while UK Sanctions List and keyless adverse-media checks work immediately).
3. Rebuild Docker image (`docker compose up -d --build`) when running the distributed stack so `external-adapters` picks up the new provider modules.
4. Rollback: revert the change commit and rebuild `external-adapters`; no database migrations or session-state migrations are involved.

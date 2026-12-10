# Tasks

Run Python commands from `cpa_app/` using `../venv/Scripts/python`.

## 1. Shared HTTP/Cache Helpers and Companies House Provider

- [x] 1.1 Create `cpa_agents/ldu/services/providers/__init__.py` and `_http.py` (configurable HTTP timeout, writable cache directory resolver targeting `cpa_agents/.adk/cache` with `/tmp/cpa_cache` fallback, and name normalisation helpers), and verify with unit tests in `tests/test_ldu_adapters.py` that cache fallback works when the primary folder is read-only.
- [x] 1.2 Implement `cpa_agents/ldu/services/providers/companies_house.py` (HTTP Basic Auth with `COMPANIES_HOUSE_API_KEY`, short-TTL in-memory cache per company number, `/company/{num}`, `/officers`, `/persons-with-significant-control`, `/charges`, and `/insolvency`, `"SURNAME, Forenames"` -> forename-first normalisation, active director/PSC filtering, and `record=None` fallback when unconfigured, `404`, or unreachable), and verify in `tests/test_ldu_adapters.py` with `httpx.MockTransport` covering active company, surname-first directors, resigned directors, PSC ownership, missing key, `404`, and timeout.

## 2. UK Sanctions List, Adverse Media, and Public Credit Check Providers

- [x] 2.1 Implement `cpa_agents/ldu/services/providers/uk_sanctions.py` (thread-safe streaming `XMLPullParser` indexing of GOV.UK `UK-Sanctions-List.xml` into a compact SQLite database `uk_sanctions.sqlite3` without keeping raw XML on disk or loading the full list into memory/context, 24h TTL, `Name1..Name6` primary-name and alias indexed lookup + fuzzy matching, official `list_version` extraction, stale-cache fallback on download error, and `unavailable` when uncached and unreachable), and verify in `tests/test_ldu_adapters.py` with sample GOV.UK XML fixtures covering clear names, individual/entity matches, alias matches, cache reuse, and network failure.
- [x] 2.2 Implement `cpa_agents/ldu/services/providers/adverse_media.py` (combining Companies House Disqualified Officers when `COMPANIES_HOUSE_API_KEY` is set, *The Gazette* insolvency/winding-up feed, and risk-keyword Google News RSS with headline party verification), and verify in `tests/test_ldu_adapters.py` that hits return `potential_match` with `sources_searched` and hit URLs, clean lookups return `clear`, and total upstream failure returns `unavailable`.
- [x] 2.3 Implement `cpa_agents/ldu/services/providers/credit_reference.py` (`CPA_CREDIT_REFERENCE_MODE=public_proxy` default combining Companies House charges/insolvency/overdue-filing flags with *The Gazette* notices under provider `"UK Public Registry Indicators (Companies House / The Gazette)"`, plus `unavailable` mode), and verify both modes and missing-company fallback in `tests/test_ldu_adapters.py`.

## 3. Gateway Wiring, Tool Provenance, Stub Removal, and Offline Test Isolation

- [x] 3.1 Wire `cpa_agents/ldu/services/adapters.py` to the four live provider functions (`companies_house`, `sanctions`, `adverse_media`, `credit_reference`), set safe default per-provider rate limits (such as `2` req/s for `companies_house`), and delete `cpa_agents/stubs/companies_house.json` and `cpa_agents/stubs/screening.json`; verify `TestClient(adapters.create_service()).get("/health")` still reports `["adverse_media", "companies_house", "credit_reference", "sanctions"]` and `tests/test_ldu_boundaries.py` passes.
- [x] 3.2 Update `cpa_agents/tools/entity.py`, `cpa_agents/tools/diligence.py`, `cpa_agents/tools/bureau.py`, and `cpa_agents/tools/__init__.py` to record authentic `provider` names instead of hardcoded `"Companies House (STUB)"`, persist `list_version` in `record_check_result`, and include matched hit summaries in screening results; verify with updated assertions in `tests/test_tools.py`.
- [x] 3.3 Add an `autouse` offline adapter fixture in `tests/conftest.py` (providing deterministic responses for `01234567` and `HIT TEST PERSON` without network calls) and update `tests/test_ldu_adapters.py` to assert authentic provider fields instead of `"STUB"`; verify the full unit, mesh, and LDU test suite passes offline with `../venv/Scripts/python -m pytest -q`.

## 4. Configuration, Docker Compose, Live Sample Case, and Documentation

- [x] 4.1 Add `COMPANIES_HOUSE_API_KEY`, `UK_SANCTIONS_URL`, `UK_SANCTIONS_REFRESH_HOURS`, and `CPA_CREDIT_REFERENCE_MODE` to `cpa_app/.env.example` and pass them through to `external-adapters` in `cpa_app/docker-compose.yml`, and document setup and fallback behavior in `cpa_app/README.md`; verify `docker compose config` succeeds without errors.
- [x] 4.2 Add sample case `cpa_app/samples/03-vertu-motors-live-demo/` (`Vertu Motors plc`, company number `05984855`, with illustrative request text, consent, and financial attachments) while keeping `01-acme-motors-increase` and `02-brightway-cars-new-dealer` unchanged; verify `GET /api/samples` in `tests/test_workbench_app.py` (or a workbench API test) lists all three sample cases cleanly.

## 5. End-to-End Integration Checks

- [x] 5.1 Run the full test suite on SQLite (`../venv/Scripts/python -m pytest -q`) and verify 0 failures, intact audit hash chains, and zero outbound network calls during `pytest`.
- [x] 5.2 Rebuild and verify `external-adapters` health and lookup endpoints in both single-process mode and `docker compose` mode (`GET /health` and `POST /lookup/sanctions`), and run `openspec validate live-external-api-adapters --strict` confirming zero validation issues.

## 6. Structured Verification Evidence & Reviewer-Friendly UI

- [x] 6.1 Preserve structured per-source verification evidence end-to-end on the backend: include authoritative verification URLs/citations in `cpa_agents/ldu/services/providers/` (`companies_house.py`, `uk_sanctions.py`, `adverse_media.py`, `credit_reference.py`), capture and persist `evidence_items` (`source`, `title`, optional `url`, optional `citation`/`date`) and `sources_searched` on `checks` and `hits_open` inside `cpa_agents/tools/diligence.py` (automatically attaching cached screening hits/matches for `(party_id, check)` so LLM summaries cannot drop URLs or multi-source details), and project them onto check register lines in `cpa_agents/rules/checks.py`.
- [x] 6.2 Update `workbench/frontend/src/api.ts` and add a shared `EvidenceSources` component used in `workbench/frontend/src/components/tabs.tsx` across manual-verification flows: render clickable `http(s)` links with headlines for web/news hits (e.g., Google News UK RSS), clear source labels and citations (plus clickable verification links where available) for official/non-URL sources (e.g., *The Gazette*, Companies House Disqualified Officers, UK Sanctions List), distinct per-source grouping when a match spans multiple sources (e.g., Google News + *The Gazette*), authoritative verification links on **Evidence** tab registry/discrepancy/credit cards and dialogs, and clean fallback to plain-text `evidence_ref` for legacy or manual checks.
- [x] 6.3 Add unit and workbench API/frontend tests verifying single-source news hits (headline + URL), multi-source hits (Google News + *The Gazette*), non-URL citations (UK Sanctions List / manual citations), registry/credit verification links, legacy `evidence_ref` fallback, and unchanged deterministic pack SHA-256 hashing; verify `../venv/Scripts/python -m pytest -q` and frontend build (`npm run build`) pass.

## Workflow follow-up

- When implementation and verification are complete, archive `live-external-api-adapters` so the delta specs merge into `openspec/specs/`.

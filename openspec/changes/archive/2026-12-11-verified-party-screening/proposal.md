# Proposal

## Why

Today UK Sanctions screening runs immediately on dealer-supplied names even when a name is misspelled, shortened, or unconfirmed against Companies House, ignores dates of birth, nationalities, and entity types in `UK-Sanctions-List.xml`, and omits active Companies House directors or individual beneficial owners (PSCs) that the dealer failed to list (or beyond the first 100 officers). Resolving official names first — through an independent Onboarding Analyst rather than the commercial case owner — and screening all active individuals with multi-attribute identity details eliminates false-negative sanctions clears and broken date-format comparisons.

## What Changes

- **Full Companies House officer & PSC pagination and identifier extraction (`P5`):** Paginate all pages of `/company/{num}/officers` and `/company/{num}/persons-with-significant-control` so large companies with >100 historical records never drop active directors or PSCs, and extract `dob` (`YYYY-MM`), `nationality`, and PSC identifiers for active individual PSCs alongside active directors.
- **Screen all active directors and individual shareholders/PSCs, not only dealer-supplied names:** Automatically add every active Companies House director and active individual PSC missing from the dealer's form into the case's party roster (`P-n`, `source: "Companies House"`, `name_resolved: true`) so full mandatory checks (`kyc`, `aml`, `sanctions`, `idv`, `adverse_media`) apply to them while still raising an `"on registry but omitted by dealer"` discrepancy.
- **Fuzzy / short-name potential matching & DOB precision normalisation (`P3`):** Normalise full dates (`YYYY-MM-DD`) to `YYYY-MM` when comparing against Companies House month/year DOBs, mark confirmed matches (`officer_id`/`psc_id` or exact normalised name + `YYYY-MM` DOB) as `name_resolved: true` (adopting the official Companies House full name while retaining the dealer's spelling as an alias), and pair misspelled, shortened (omitted middle name), name-only, or ambiguous names with their candidate Companies House record(s) as `potential_match` discrepancies with `name_resolved: false`.
- **BREAKING — Onboarding Analyst-only discrepancy & identity resolution (3 controlled modes):** Restrict registry/name discrepancy resolution (`resolve_discrepancy`) strictly to `onboarding_analyst` (**refusing** `account_manager` and `wholesale_manager` to preserve front-office / KYC separation of duties), routing unresolved discrepancies to the Onboarding Analyst queue with three modes:
  1. **Mode A (Adopt Official Companies House Record — default when candidates exist):** One-click selection copies read-only `official_name`, `dob`, `nationality`, and `ch_officer_id` from Companies House (no manual typing) while keeping the dealer spelling in `aliases`.
  2. **Mode B (Manual Identity Entry with Mandatory Documentary Evidence — fallback when not on Companies House):** Allows entering `official_name`, `dob`, and `nationality` only when backed by a mandatory ID document evidence reference.
  3. **Mode C (Dismiss / Not an Active Party):** Marks an erroneously listed or resigned dealer-supplied entry as inactive/excluded with an audited rationale so mandatory checks no longer apply to a non-party.
- **Gate UK Sanctions strictly behind official name resolution & auto-screen on resolve (`P1`):** Refuse `sanctions_screen` while a party has `name_resolved == false` (holding `<party_id>/sanctions` open/blocked in the check register rather than marking an unverified name `clear`), and **automatically execute UK Sanctions and Adverse Media screening immediately** when the Onboarding Analyst resolves a party's identity (without requiring an extra **Run preparation** run). Any subsequent change to a party's official name or DOB flips prior screening results to `reperform`.
- **Strict agent vs. human manual-check boundary & entity-only (`P-0`) automated KYC/AML:** Forbid AI agents from recording `manual: true` checks (preventing false `complete · manual` badges on agent-recorded `"unavailable"` results). Automatically complete `kyc` and `aml` (`clear`, non-manual) **only for the corporate dealer entity (`P-0`)** once verified `active` on Companies House with no entity mismatch or insolvency history, while keeping **`kyc`, `aml`, and `idv` strictly `open` (manual human verification)** for **all** directors, shareholders, and UBOs (`P-1..P-n`, both unresolved and Companies House-confirmed) until an Onboarding Analyst or Financial Crime Analyst records a manual check in the Workbench UI.
- **Multi-attribute UK Sanctions List indexing & screening (`P2`):** Index `<IndividualDetails>` (`<DOBs>` and `<Nationalities>`) and filter by `<IndividualEntityShip>` (`Individual` vs `Entity`) in `uk_sanctions.sqlite3`; screen both the official full name and any dealer-supplied aliases, rule out targets whose DOB conflicts at the finest shared precision (`YYYY-MM-DD`, `YYYY-MM`, or `YYYY`), and surface target DOBs and nationalities on `potential_match` hits for Financial Crime Analyst disposition.

## Capabilities

### New Capabilities
<!-- None: all behaviors refine existing capabilities -->

### Modified Capabilities
- `external-data-verification`: Paginate all Companies House officer and PSC pages, extract individual PSC DOB/nationality/IDs, and index/screen UK Sanctions List designations using DOBs, nationalities, and `Individual` vs `Entity` type alongside primary names and aliases.
- `party-identity`: Track `name_resolved`, `aliases` (`supplied_name`), and inactive/dismissed non-parties; add omitted active Companies House directors and individual PSCs to the party roster.
- `evidence-assembly`: Normalise `YYYY-MM-DD` vs `YYYY-MM` DOB comparison, pair misspelled/shortened names as `potential_match` discrepancies with candidate Companies House records, and restrict discrepancy resolution strictly to `onboarding_analyst` using the three resolution modes.
- `due-diligence-screening`: Gate `sanctions_screen` behind `name_resolved == true`, keep `idv` and `aml` as manual verification, auto-trigger UK Sanctions and Adverse Media upon party identity resolution, and mark screening `reperform` if a party's official name or DOB changes after screening.
- `human-decisions`: Change `resolve_discrepancy` role permission exclusively to `onboarding_analyst` (refusing `account_manager` and `wholesale_manager`), enforce required fields per resolution mode (candidate selection vs mandatory evidence reference for manual entry vs dismissal reason), and audit before applying.
- `workbench-ui`: Route unresolved registry discrepancies to the Onboarding Analyst's queue, provide the 3-mode resolution dialog on the **Evidence** tab (read-only Companies House candidate picker, evidenced manual fallback, or dismiss non-party), and display sanctions target DOB/nationality on **Checks** hits.

## Impact

- **Code:**
  - `cpa_agents/ldu/services/providers/companies_house.py`, `cpa_agents/ldu/services/providers/uk_sanctions.py`, `cpa_agents/ldu/services/adapters.py`
  - `cpa_agents/rules/registry.py`, `cpa_agents/rules/parties.py`, `cpa_agents/rules/checks.py`, `cpa_agents/tools/entity.py`, `cpa_agents/tools/diligence.py`
  - `workbench/permissions.py`, `workbench/gates.py`, `workbench/app.py`
  - `workbench/frontend/src/api.ts`, `workbench/frontend/src/components/tabs.tsx` (plus 3-mode discrepancy resolution dialog)
  - `cpa_agents/ldu/architecture_map.json` (if tool/state signatures change) and tests (`tests/test_ldu_adapters.py`, `tests/test_tools.py`, `tests/test_workbench_app.py`)
- **Dependencies & Cache:** No new dependencies. Bump `uk_sanctions.sqlite3` schema version key in `meta` so existing local/Docker SQLite caches automatically re-index once with `dobs` and `nationalities`.

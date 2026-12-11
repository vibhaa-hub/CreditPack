# Design

## Context

See `proposal.md` — Why for motivation. Four architectural constraints in the current codebase shape the design:
1. **Workflow sequencing (`cpa_agents/mesh/orchestrator.py`):** `entity_structure_agent` already runs strictly before `due_diligence` (`dd_sanctions_agent || dd_identity_agent || dd_adverse_media_agent`). Therefore `compare_with_registry` has already compared dealer-supplied parties against `registry_record` before `due_diligence` begins.
2. **LDU boundary (`tests/test_ldu_boundaries.py` & `architecture_map.json`):** `tools/*.py` may import `cpa_agents.rules` and `cpa_agents.ldu`, never sibling tool modules; `workbench/gates.py` may call `cpa_agents.rules` and `cpa_agents.ldu.services.adapters` directly for deterministic screening without invoking an LLM run.
3. **Offline deterministic tests (`tests/conftest.py`, `tests/fakes.py`):** Existing unit tests sometimes call `record_party` + `sanctions_screen` directly without running `companies_house_lookup` / `compare_with_registry`, whereas full mesh/integration tests run `compare_with_registry` against `01234567` (`A. Director`, DOB `1975-06`).
4. **Separation of duties (`workbench/permissions.py`):** Front-office commercial roles (`account_manager`, `wholesale_manager`) prepare the case and review narrative, `onboarding_analyst` performs KYC/CDD verification (`record_cra`, `record_manual_check`), and `financial_crime_analyst` adjudicates screening hits (`disposition_hit`).

## Goals / Non-Goals

**Goals:**
- Ensure every active Companies House director and active individual PSC is added to `parties` and screened, across all paginated Companies House pages.
- Prevent UK Sanctions screening from ever returning a premature `clear` on an unresolved, misspelled, or unconfirmed name (`name_resolved == false`), while running UK Sanctions + Adverse Media deterministically the instant an `onboarding_analyst` resolves the party's official name.
- Index and evaluate dates of birth, nationalities, aliases, and `Individual` vs `Entity` type in `uk_sanctions.sqlite3`.
- Keep `idv` and `aml` as manual verification checks.

**Non-Goals:**
- Automated third-party document/biometric ID&V or commercial AML CDD integrations (`idv` and `aml` intentionally stay manual).
- Changing the ADK agent graph topology or adding new LLM agents/LDUs.

## Decisions

### D1. Companies House pagination and individual PSC identifiers (`companies_house.py`)
- Add `_get_paginated_items(client, base_url, page_size=100, max_pages=20)` looping `start_index = 0, 100, ...` until `len(items) < page_size` or `start_index + len(items) >= total_results`, used for both `/officers` and `/persons-with-significant-control`.
- Extract `psc_id` (from `links.self`), `dob` (`YYYY-MM` from `date_of_birth.year`/`month`), and `nationality` on active individual PSC entries (`corporate == False`), mirroring `_officer()`.
- *Alternative considered:* Increasing `items_per_page` alone — rejected because Companies House caps `items_per_page` at `100`.

### D2. DOB precision normalisation, fuzzy/short-name potential matching, and full active roster (`rules/registry.py`, `tools/entity.py`)
- **DOB normalisation (`P3`):** Add `norm_ym(dob)` extracting `YYYY-MM` from either `YYYY-MM` or `YYYY-MM-DD`. Use `norm_ym` in both `parties.py` and `registry.py` so `"1975-06-14"` matches Companies House `"1975-06"`.
- **Three-tier matching in `compare_people`:**
  1. *Confirmed link (`name_resolved = True`):* Exact `officer_id`/`psc_id`, OR exact normalised name + matching `YYYY-MM` DOB with a unique match. Adopts the official Companies House full name onto `party["name"]` (preserving any differing dealer spelling in `party["aliases"]`), sets `ch_officer_id` (or `ch_psc_id`), fills `nationality` if blank, and sets `name_resolved = True`.
  2. *Potential match (`name_resolved = False`):* Exact name without DOB (`identity matched on name only`), multiple registry people sharing the name (`ambiguous`), first+last token match (omitted middle name, e.g. `"Robert Forrester"` vs `"Robert Thomas Forrester"`), matching `YYYY-MM` DOB with surname/token similarity >= `0.75`, or overall `SequenceMatcher` name similarity >= `0.80` (e.g. `"Robbert Forester"` vs `"Robert Thomas Forrester"`). Emits a discrepancy carrying `party_id` and `candidate_records: [{name, officer_id, dob, nationality, role}]`, leaving `name_resolved = False`.
  3. *Unmatched (`name_resolved = False` vs CH-added `name_resolved = True`):*
     - Dealer-supplied party with no CH candidate -> discrepancy `"supplied but not on registry"`, `name_resolved = False`.
     - Active CH director or active individual PSC not matched (and not a candidate on an open potential match? Wait: even better — unmatched active CH individuals are added to `state["parties"]` as new `P-n` parties with `source: "Companies House"`, `name_resolved: True`, and their CH `dob`/`nationality`/`ch_officer_id`, while recording `"on registry but not supplied"` referencing that new `party_id`!). Note: if a CH officer is paired as a `potential_match` candidate for a dealer-supplied party `P-k`, we attach them as `candidate_records` on `P-k`'s discrepancy rather than creating a duplicate extra party; if the Onboarding Analyst later chooses Mode B/C instead of linking that CH candidate, `_resolve_discrepancy` adds the unlinked active CH officer as its own `P-n` party and screens them immediately so no active CH officer can ever be skipped!
- When `registry_record.status` is `"not_found"` or `"unavailable"`, `compare_with_registry` (and `companies_house_lookup`) marks dealer-supplied parties `name_resolved = False` so UK Sanctions waits until the Onboarding Analyst confirms identity via Mode B.

### D3. Gating UK Sanctions on `name_resolved` and re-performing on identity edits (`tools/diligence.py`, `rules/checks.py`)
- `party["name_resolved"]` defaults to `None` when recorded via `record_party` before registry comparison, and is explicitly set to `True` or `False` by `companies_house_lookup` / `compare_with_registry` (entity `P-0` is `name_resolved = True` when `registry_record.status == "active"` and entity name matches, or when `registry_record` has not been queried in isolated unit tests; `False` when entity name differs or company is `not_found`).
- In `sanctions_screen(party_id)`: if `p.get("name_resolved") is False`, return `{"status": "blocked", "party_id": p["party_id"], "reason": "official name unresolved: Onboarding Analyst must resolve Companies House discrepancy before UK Sanctions screening"}` without calling `adapters.lookup("sanctions", ...)` and without recording a `clear` check.
- Every recorded screening check (`sanctions`, `adverse_media`) stores `screened_name = p["name"]` and `screened_dob = norm_ym(p.get("dob"))`.
- In `rules/checks.py`:
  - `parties_from_state` skips parties with `p.get("dismissed") == True`.
  - `register_status`: if `line["check"] == "sanctions"` and `party.get("name_resolved") is False`, status is `"open"` with reason `"Awaiting official name resolution by Onboarding Analyst on Evidence tab before UK Sanctions screening"` (blocking DT-2 `R2` even if an old record existed).
  - If a completed `sanctions` or `adverse_media` check's `screened_name` or `screened_dob` differs from the party's current `name` or `norm_ym(dob)`, status becomes `"reperform"` (`"party identity updated since screening — re-screen required"`).

### D4. Multi-attribute UK Sanctions SQLite index v2 (`providers/uk_sanctions.py`, `adapters.py`)
- Bump `SCHEMA_VERSION = "2"` in `uk_sanctions.sqlite3` `meta` table; ` _db_meta` treats any DB missing `schema_version == "2"` as expired so existing caches seamlessly rebuild once.
- When streaming `<Designation>` in `UK-Sanctions-List.xml`:
  - Extract all `<DOB>` text values under `.//DOBs/DOB` (and `.//DOB`), normalising `DD/MM/YYYY`, `MM/YYYY`, `YYYY-MM-DD`, or `YYYY` into ISO prefixes (`YYYY-MM-DD`, `YYYY-MM`, or `YYYY`), stored as JSON array `dobs_json` on `targets`.
  - Extract all `<Nationality>` / `<Country>` text values under `.//Nationalities/*`, stored as JSON array `nationalities_json` on `targets`.
- Querying & filtering:
  - Accept `party` as either a `str` or identity `dict` (`{name, aliases, dob, nationality, individual}`).
  - Search `norm_name` / tokens across `[name, *aliases]`.
  - Filter `entity_type`: when `individual is True`, exclude rows where `entity_type.lower() == "entity"` or `"ship"`; when `individual is False`, exclude rows where `entity_type.lower() == "individual"`.
  - Compare DOBs at finest shared precision (`min(len(p_dob), len(t_dob))` across `4`, `7`, or `10` chars when formatted `YYYY[-MM[-DD]]`): if a target lists DOB(s) and **every** listed DOB conflicts with the party's DOB at shared precision, exclude that target (`dob differs`). Otherwise include `dobs` and `nationalities` in the returned match dict (and format them into `evidence_items` citations so the Financial Crime Analyst sees them in **Checks**).

### D5. Onboarding Analyst-only 3-mode resolution + immediate deterministic auto-screening (`workbench/permissions.py`, `gates.py`, `app.py`, `tabs.tsx`)
- **Permissions & Queue:**
  - `ACTIONS["resolve_discrepancy"] = ("onboarding_analyst",)` in `workbench/permissions.py` (`account_manager` and `wholesale_manager` receive HTTP `403` + `access_denied` audit event).
  - `waiting_on` in `workbench/app.py` emits `("onboarding_analyst", ...)` for unresolved `registry_discrepancies`.
- **Three resolution modes in `Gates._resolve_discrepancy`:**
  - Non-party discrepancies (e.g. `entity` address/legal_form or `ownership` %): require `resolution` rationale as before (performed by `onboarding_analyst`).
  - Party discrepancies (`d.get("party_id")` present):
    - `mode == "adopt_ch"` (Mode A, default when `candidate_records` non-empty): requires `candidate_idx` (or `officer_id`) + `resolution`. Copies read-only `name`, `dob`, `nationality`, and `ch_officer_id` from the selected candidate in `registry_record` / `candidate_records`, appends the prior `party["name"]` to `party["aliases"]` if different, sets `name_resolved = True`. Any *other* unchosen active CH candidates on that discrepancy that remain unlinked to any party are added as new `P-n` parties (`name_resolved = True`) so they are also screened.
    - `mode == "manual_evidence"` (Mode B, fallback): requires non-empty `official_name`, `evidence_ref` (ID document citation), and `resolution` (optional `dob`, `nationality`). Updates party, preserves prior name in `aliases`, sets `name_resolved = True`.
    - `mode == "dismiss"` (Mode C): requires `resolution`. Sets `party["dismissed"] = True`, removes open checks/hits requirement via `parties_from_state` exclusion.
- **Immediate deterministic auto-screening (no LLM run needed):**
  - Right inside `_resolve_discrepancy`, for every party whose `name_resolved` just transitioned to `True` (and any newly added unlinked CH candidate party):
    - Deterministically invoke `adapters.lookup("sanctions", party=...)` and `adapters.lookup("adverse_media", party=..., registered_number=...)` (via a pure helper shared with `diligence.py`), build `checks` entries (with `screened_name`, `screened_dob`, `list_version`, `evidence_items`, `sources_searched`) and any `hits_open` entries, and persist the entire state delta + `human_decision` audit event atomically (triggering SSE refresh across open browsers).

### D6. Strict agent vs. human manual-check boundary and entity-only (`P-0`) automated KYC/AML (`rules/checks.py`, `tools/diligence.py`, `cpa-due-diligence-screening/SKILL.md`)
Live testing with `03-vertu-motors-live-demo` revealed two failure modes in `dd_identity_agent`: (1) the LLM passed `manual=True, performed_by="dd_identity_agent", result="unavailable"`, which triggered `checks.py`'s `REQ-092` manual-alternative completion rule and falsely displayed `complete · manual`; and (2) the LLM marked `kyc="clear"` on Companies House-added directors (`P-5..P-8`).
- **Hard guard against agent `manual=True`:**
  - `rules/checks.py` (`is_agent_actor` + `validate_manual`): any record whose `performed_by` is an agent identifier (`*_agent`, `agent`, `system`) fails `validate_manual`, so an agent-written record can never satisfy the `manual` completion branch in `register_status`.
  - `tools/diligence.py` (`record_check_result`): if `manual=True` and `performed_by` is an agent identifier (`ch.is_agent_actor(performed_by)` or `performed_by == tool_context.agent_name`), force `manual = False` (while preserving `{"status": "error"}` when `manual=True` is called with `performed_by=""` in unit tests).
- **Entity (`P-0`) vs. Director/Party (`P-1..P-n`) KYC, AML, and ID&V:**
  - **Company entity (`P-0`):** When `registry_record.status == "active"`, `has_insolvency_history` is not `True`, and `entity_name_resolved` is not `False`, `dd_identity_agent` records both `P-0` `kyc` and `P-0` `aml` as `clear` (`manual=False`) citing the verified active Companies House statutory registration, filing status, and officer/PSC register (otherwise `unavailable`, `manual=False`).
  - **Directors, shareholders, and UBOs (`P-1..P-n`):** In `record_check_result`, when called by `dd_identity_agent` in live runs (`tool_used != "stub"`), any attempt to record `clear` for `kyc`, `aml`, or `idv` on `party_id != "P-0"` is coerced to `unavailable` (`manual=False`) so every director/individual party's `kyc`, `aml`, and `idv` lines stay `open` on the **Checks** tab until a human analyst (`onboarding_analyst` or `financial_crime_analyst`) records manual verification via `Gates._record_manual_check`.
  - Update `cpa_agents/skills/cpa-due-diligence-screening/SKILL.md` (`## Sub-agent: identity` and `## Sub-agent: sanctions`) to match these exact rules.

## Risks / Trade-offs

- **[Existing SQLite cache `uk_sanctions.sqlite3` lacks `dobs`/`nationalities` columns]** → `SCHEMA_VERSION = "2"` check in `_db_meta` triggers an automatic one-time re-stream into a temp file and atomic swap without manual intervention.
- **[Fuzzy matching false pairings on very short names]** → Require either first+last significant token match, DOB match + >= `0.75` similarity, or >= `0.80` `SequenceMatcher` ratio on names with >= 2 tokens; any potential pairing still requires explicit Onboarding Analyst confirmation before screening runs.
- **[Breaking role change on `resolve_discrepancy`]** → Explicitly requested for front-office / KYC separation of duties; update `tests/test_workbench_app.py` to verify `account_manager` (`jsmith`) is refused with `403` and `onboarding_analyst` (`ob4`) succeeds.

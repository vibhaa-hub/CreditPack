# Proposal

## Why

Every party (entity, director, shareholder, UBO) is identified by its name alone, everywhere: party records, the check register, check results, hits, dispositions, exceptions, registry comparison and screening. Two different people with the same name (common in Companies House, bureau, screening and KYC data) are merged into one. One person's clear result, ID&V or hit disposition then counts for the other. Free-text party names also break matching the other way. In the sample case 2 run, every check the agents recorded was written as "Brightway Cars Ltd (registered number 01234567)…", matched no register line, and the gate reported those checks as outstanding.

## What Changes

- Every party gets a unique, system-assigned `party_id` (`P-0` for the dealer entity, `P-1`, `P-2`, … for the others). A party also carries identifiers where known: date of birth (month and year), nationality, address, Companies House officer ID, and company number for corporate parties.
- One party can hold several roles (for example director and shareholder), instead of being duplicated per role.
- Identity resolution is deterministic: two records are the same party only on a matching officer ID or company number, or on a matching name plus date of birth. A name match alone never merges.
- A new party whose name matches an existing party, with no identifier to tell them apart, is kept separate and recorded as a **possible duplicate**. It blocks submission (R1) until the case owner confirms they are different people or merges them, as an audited human decision.
- **BREAKING (tools):** `record_check_result`, `sanctions_screen`, `adverse_media_search`, `request_hit_disposition` and `record_verification` take a `party_id` instead of free-text names, and refuse an unknown ID with the list of valid ones.
- Check results, open hits, dispositions, manual checks and exceptions are keyed by `party_id`. The register matches results by `party_id` only.
- Screening adapters receive the party's identifiers (name, date of birth, nationality, individual or company), not the name alone. The stubs use date of birth to tell a namesake from a listed person.
- Registry comparison links a supplied party to a Companies House officer by officer ID, or by name plus date of birth. A link on name alone, or a name shared by two officers, becomes a discrepancy for the case owner.
- The workbench shows party IDs and identifiers, offers a party picker (not free text) for manual checks, and gets a "resolve possible duplicate" action for case owners.
- **BREAKING (stored state):** cases prepared before this change have no party IDs and must be re-run. There is no migration (prototype data).

## Capabilities

### New Capabilities
- `party-identity`: party records with unique IDs, identifiers and roles, identity resolution rules, possible-duplicate detection and the human resolution of duplicates.

### Modified Capabilities
- `due-diligence-screening`: the register, check results, hits and dispositions are keyed by `party_id`. Screening receives identifiers. An unknown party ID is refused.
- `evidence-assembly`: registry comparison links people by officer ID or name plus date of birth. A name-only link or an ambiguous name is a discrepancy. The stubs carry officer IDs and dates of birth.
- `pack-completeness-gate`: R1 blocks on an unresolved possible duplicate. R2 and R6 exception items name the `party_id`.
- `human-decisions`: a manual check and a hit disposition name a `party_id`. There is a new decision to resolve a possible duplicate (confirm distinct, or merge).
- `workbench-ui`: party IDs are shown in the Evidence and Checks tabs, manual checks use a party picker, and possible duplicates get a resolve dialog.

## Impact

- Code: `cpa_agents/tools/entity.py`, `tools/diligence.py`, `rules/checks.py`, `rules/registry.py`, `rules/gate.py`, `ldu/services/adapters.py`, `stubs/companies_house.json`, `stubs/screening.json`, the entity-structure and due-diligence skills, `workbench/gates.py`, `workbench/permissions.py`, `workbench/frontend/src/api.ts` and `components/tabs.tsx`, `run.py`, and sample 01's request text.
- Tests: check-rules, gate-rules, tools, registry-rules, human-decisions, workbench-app, mesh and LDU-adapter tests that build parties or checks by name.
- Docs: the architecture doc sections for the entity-structure and due-diligence agents, tools, the gate rules and workbench actions.
- Out of scope: document ingestion still cannot record parties. People named only in uploaded documents remain unscreened (a separate follow-up). Real KYC and ID&V providers are also out of scope.

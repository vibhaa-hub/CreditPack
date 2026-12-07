# Tasks

## 1. Party identity rules (`rules/parties.py`)

- [x] 1.1 Add `party_list(state)` (entity synthesised as `P-0` with `company_number = registered_number`, then stored parties) and `find(state, party_id)`; verify with new unit tests in `tests/test_party_identity.py`
- [x] 1.2 Add `resolve(parties, candidate)` implementing the D2 order (explicit ID → officer ID / company number → name + DOB → different DOB → name only = possible duplicate → new); verify each spec scenario in `party-identity/spec.md` as a unit test
- [x] 1.3 Add `merge(state, keep, drop)` that unions roles, fills identifiers, refuses conflicts and rewrites `party_id` in checks, hits_open, hit_dispositions, exception items, verifications and registry_discrepancies; verify with unit tests for a clean merge and a conflicting-DOB refusal

## 2. Recording parties and registry linking

- [x] 2.1 Rework `tools/entity.py: record_party` to accept `party_id`, `dob`, `nationality`, `address`, `ch_officer_id`, `company_number`, store `roles` and `party_seq`, use `resolve()`, and append to `possible_duplicates`; verify with tool tests (two roles on one ID, namesakes with and without DOB, conflicting update refused)
- [x] 2.2 Rework `rules/registry.py: compare_people` and `compare_with_registry` to link by officer ID or name + DOB, write `ch_officer_id` onto linked parties, and emit "identity matched on name only" and "ambiguous" discrepancies carrying party IDs; verify in `tests/test_registry_rules.py`
- [x] 2.3 Make `record_verification` take `party_id` and refuse unknown IDs; verify with a tool test
- [x] 2.4 Update `stubs/companies_house.json` officers and shareholders with `officer_id` and `dob`; verify `tests/test_ldu_adapters.py` and a stub-label test pass
- [x] 2.5 Update `skills/cpa-entity-structure/SKILL.md` (identifiers, `party_id` for added roles); verify `tests/test_skills.py` passes

## 3. Checks, hits and screening keyed by party ID

- [x] 3.1 Rework `rules/checks.py`: `parties_from_state` delegates to `party_list`; register lines carry `party_id`, `party_name` and `item = "<party_id>/<check>"`; `latest()` and `register_status()` match on `party_id` only; verify `tests/test_check_rules.py` including a namesake scenario
- [x] 3.2 Rework `tools/diligence.py`: `record_check_result`, `sanctions_screen`, `adverse_media_search` and `request_hit_disposition` take `party_id`, refuse unknown IDs with the party list, and store `party_id` and `party_name` on checks and hits; verify with tool tests, including the case 2 free-text name being refused
- [x] 3.3 Change `ldu/services/adapters.py` sanctions and adverse media to take an identity dict and use stub DOB to tell namesakes apart; add a `dob` to the "HIT TEST PERSON" entry in `stubs/screening.json`; verify adapter tests (DOB differs → clear, DOB unknown → potential_match), including through the LDU HTTP endpoint
- [x] 3.4 Update `skills/cpa-due-diligence-screening/SKILL.md` to work from register `party_id`s and never invent parties; verify `tests/test_skills.py` passes

## 4. Gate

- [x] 4.1 In `rules/gate.py`, add the R1 gap per unresolved possible duplicate, use `party_id` items for R2 exceptions, and show "name (party ID)" in R2 and R3 reasons; verify `tests/test_gate_rules.py` with new scenarios (duplicate blocks, exception is per party ID)

## 5. Workbench and simulated humans

- [x] 5.1 In `workbench/gates.py`, key disposition evidence and manual checks on `party_id` (refusing unknown IDs), and add `resolve_duplicate_party` (distinct or merge, reason required, uses `rules/parties.merge`); register it in `workbench/permissions.py` for case owners and in `PACK_EDITS`; verify `tests/test_human_decisions.py` and `tests/test_workbench_app.py` (owner-only, audited before apply, merge moves checks)
- [ ] 5.2 In the frontend (`api.ts`, `components/tabs.tsx`), show the party ID beside names, show roles and identifiers in the parties table, use a party picker in the manual-check dialog, and add a possible-duplicates list with a resolve dialog in the Evidence tab; verify with `npm run build` and by loading a case with namesakes in the workbench
- [ ] 5.3 Update `run.py` (`humans_act` uses `party_id`, resolves name-only discrepancies and possible duplicates) and add DOBs to the sample 01 request text and run.py's `REQUEST`, so case 1 still reaches PASS; verify by running `python run.py` and checking the gate at submission

## 6. Integration and documentation

- [x] 6.1 Run the full suite (`python -m pytest -q`) and fix remaining fixtures that build parties or checks by name; verify zero failures
- [ ] 6.2 Re-run sample case 2 with the trace script and confirm the agents' checks now count against register lines (no "outstanding" for checks the agents recorded) and that namesake handling shows in the trace
- [x] 6.3 Update the architecture doc (entity-structure and due-diligence agents, tool signatures, store state keys, gate R1, workbench actions, and the section 2, 3.4 and 5.1 diagrams if their nodes change); verify each touched section reads correctly

## 7. Registry identifiers only from a confirmed link (D10)

- [x] 7.1 Remove `ch_officer_id` from `record_party` so only `compare_with_registry` sets it, and make a "dealer entity" role refusal say the dealer is always `P-0`; verify with tool tests (officer ID not accepted; link sets it; entity refusal message)
- [x] 7.2 Update the entity-structure skill: party details are dealer-supplied only, never copied from the registry record, and the dealer is `P-0`; verify `tests/test_skills.py`
- [x] 7.3 Update the `record_party` row in the architecture doc's Agent and tool reference tab; verify the row reads correctly

## Workflow follow-up

- Archive the change with `openspec archive unique-party-identity` after review, and sync the delta specs into `openspec/specs/`.

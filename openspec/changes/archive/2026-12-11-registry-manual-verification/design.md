# Design

## Context

See proposal.md (Why). Current state:

- **Unavailable registry.** `companies_house_lookup` writes `registry_record = {status: "unavailable", retrieved, provider}` (`cpa_agents/tools/entity.py`).
  - `compare_with_registry` then returns "no registry record to compare", so no discrepancies are raised.
  - The gate (`cpa_agents/rules/gate.py`) only ages `registry_record` for R6, so the unavailable record reads as a fresh result.
  - Due diligence records `P-0` KYC/AML as `unavailable`, which already blocks under R2 when checks are required. The comparison of the dealer's directors and shareholders against the register has no stand-in.
- **Resolutions wiped on rerun.** `compare_with_registry` ends with `st["registry_discrepancies"] = [{**d, "resolved_by": None} ...]`, and the not-found path calls `_not_found_discrepancies` the same way.
  - `_resolve_discrepancy` (`workbench/gates.py`) writes `resolved_by`, `resolution`, optionally `resolution_mode`, and `auto_screened`.
  - It may also change `parties` (official name, added registry party, dismissed party), so a rerun can legitimately produce a different set of discrepancies.
- **Human actions.** Each one is a handler `_<action>` in `workbench/gates.py`, given roles in `workbench/permissions.py` (`ACTIONS`, `PACK_EDITS`) and posted to `/api/cases/{sid}/act/{action}`.
  - They are refused while a run is in progress.
  - `record_credit_report` (uncommitted in the working tree) already validates a case document, a date and a provider.

**Impact report** (`python -m cpa_agents.ldu.impact` on the proposal in the hand-off; the map was current):

| Kind | Result |
|---|---|
| Changes | changed agent `entity_structure_agent`; added human actions `record_registry_verification`, `record_consent` |
| Conflicts | none |
| Overlaps | `entity_structure_agent` shares CAP-03 with LDUs `external-adapters` and `workbench-api`: intended (the adapter serves the lookup; workbench-api hosts entity human actions such as `resolve_discrepancy`) |
| Reuse | none flagged; see Decisions for what is reused |
| Warnings | none |
| Touch points | `tools/__init__.py` (no change expected), `cpa-entity-structure` skill, `rules/gate.py` + `tests/test_gate_rules.py`, `workbench/permissions.py`, `workbench/gates.py`, `workbench/app.py` (no new endpoint), `tabs.tsx`, `architecture_map.json`, architecture doc (section 7 gate, roles table, agent and tool reference) |

The impact tool cannot model three touch points; these were found by reading the code:
- the gate will read `registry_verification`;
- the human actions write `registry_verification` and `info_items`;
- `cpa-due-diligence-screening` and `mesh/agents.py` read `registry_record` and should also see `registry_verification`.

## Goals / Non-Goals

**Goals:**
- An unavailable registry can never pass the gate silently.
- A human registry, credit or consent record is never overwritten by an agent run.
- Reruns stop undoing analyst work when nothing has changed.

**Non-Goals:**
- Reading or extracting data from the uploaded evidence. The person types the facts in, and the file is kept as evidence.
- Treating a manual registry verification as clearing `P-0` KYC/AML. Those stay manual checks (`record_manual_check`), as today.
- Changing which role resolves registry discrepancies.
- Changing the workflow graph, LDUs or agents' positions.

## Decisions

1. **A separate `registry_verification` key, not `registry_record`.**
   - `companies_house_lookup` rewrites `registry_record` on every run, so storing the manual verification there would repeat the `credit_reference` overwrite bug.
   - A separate key also keeps two things apart: a live record with its discrepancies, and a person's attestation.
   - Alternative rejected: `registry_record.basis = manual_verification` with a "don't overwrite" guard in the lookup. That would hide a later live record, which is better evidence.

2. **The live record takes precedence over the manual verification.**
   - The gate checks for a manual verification only when `registry_record.status == "unavailable"`.
   - If a rerun gets a live record, the normal comparison and discrepancies apply, and `registry_verification` stays as history.
   - `not_found` keeps its existing blocking discrepancy. Not found is a positive finding, not an outage, so a manual verification does not replace it.

3. **"differences found" blocks, with an exception as the way out.**
   - A free-text list of differences cannot be turned into structured discrepancies reliably.
   - So the gate raises one R1 gap: "registry differences recorded by the Onboarding Analyst".
   - It clears through the existing authorised-exception mechanism (`_exception_for`, as R6 already uses), keyed on that gap's item.
   - Alternative rejected: making the analyst enter structured discrepancies by hand. That is too heavy for an outage fallback.

4. **The resolution carry-over matches the whole discrepancy.**
   - The key is `(party_id, field, supplied, registry, issue)`, all normalised by `str()`.
   - On a match, copy `resolved_by`, `resolution`, `resolution_mode` and `auto_screened` from the previous list.
   - This happens in one helper used by both the comparison path and the not-found path, so they cannot drift apart.
   - Alternative rejected: matching on `field` + `party_id` only. A changed registry value would keep a stale resolution.

5. **The roles follow who holds the evidence.**
   - **Registry verification: Onboarding Analyst.** The analyst already resolves registry discrepancies, so verification sits with the same role.
   - **Consent: case owners.** They receive the dealer's forms and own the upload.
   - Both are pack edits, so Credit is refused (REQ-088).

6. **Reuse:**
   - A small helper, `_case_document(st, doc_id)`, plus date parsing, shared by `record_credit_report`, `record_registry_verification` and `record_consent`.
   - Consent reuses the information item shape that `record_info_item` writes: `info_class: consent`, `provider` = the recorder, `source` = the document filename, `confidence: high`, plus `doc_id`.
   - Alternative rejected: a new "registry" check type in `record_manual_check`. Its fields (party ID, DT-3 result) and the mandatory check register model per-party screening, not an entity-level comparison, and it would also open the action to Financial Crime Analysts.

7. **A human writing the partitioned `info_items` key.**
   - Human actions are refused while a run is in progress, and partitions are merged when a run ends, so the merged view the handler reads equals the base list.
   - It writes `existing + [item]` to the base key, as `record_manual_check` does with `checks`.
   - A test asserts that nothing is duplicated.

## Risks / Trade-offs

- **[Risk] A manual verification goes stale unnoticed** → R6 ages it from its own date, under the registry validity policy.
- **[Risk] A carried-over resolution hides a real change in the parties' data** → The match includes supplied and registry values, so any change in either produces an unresolved discrepancy.
- **[Risk] Partition writes race with a run** → Actions are refused while a run is in progress (existing behaviour, covered by spec). The duplication test guards the assumption.
- **[Trade-off] "differences found" can only be cleared by an exception** → Acceptable for an outage fallback. When the registry returns, a rerun gives structured discrepancies.

## Migration Plan

- **State:** no data migration. Existing cases have no `registry_verification`.
  - A case whose `registry_record` is currently `unavailable` will start blocking under R1. That is intended, and the Gate tab names the action.
  - Existing resolutions are kept from the next rerun onward.
- **Deployment:** deploy every LDU, because the change touches shared code (`rules/gate.py`, `tools/entity.py`) and the manifest is unchanged. Rebuild the UI.
- **Rollback:** revert the commit. `registry_verification` and consent items left in state are harmless to the old code.

## Open Questions

- Whether the Credit policy owner wants a dedicated validity period for manual registry verifications, instead of `validity_days.registry_result`. This can be added later as a policy parameter without changing this design.

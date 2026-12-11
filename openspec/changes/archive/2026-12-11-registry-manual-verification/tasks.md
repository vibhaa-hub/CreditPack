# Tasks

## 1. Discrepancy resolutions survive reruns

- [x] 1.1 Add a helper in `cpa_agents/tools/entity.py` that takes the previous and new discrepancy lists and copies `resolved_by`, `resolution`, `resolution_mode` and `auto_screened` onto each new discrepancy identical on (party_id, field, supplied, registry, issue). New or changed ones get `resolved_by: None`.
- [x] 1.2 Use it at the end of `compare_with_registry` (replacing the blanket `resolved_by: None`) and in both not-found paths (`companies_house_lookup` and `compare_with_registry`).
- [x] 1.3 Tests in `tests/test_tools.py`: an unchanged resolved discrepancy keeps its resolution after a rerun; a changed registry value comes back unresolved; the not-found discrepancy keeps its resolution.

## 2. Gate rules

- [x] 2.1 In `cpa_agents/rules/gate.py`, when `registry_record.status == "unavailable"`:
  - no `registry_verification` → R1 BLOCK "registry verification outstanding", with the action for the Onboarding Analyst to record a manual registry verification with evidence;
  - outcome "differences found" → R1 BLOCK "registry differences recorded by the Onboarding Analyst" (item `registry/manual_verification`), unless `_exception_for(state, "R1", that item)` turns it into an advisory.
- [x] 2.2 R6: when the record is unavailable and a verification is on file, age the registry result from `registry_verification.as_at`.
- [x] 2.3 Tests in `tests/test_gate_rules.py`:
  - unavailable with no verification blocks;
  - verification "matches" clears it;
  - "differences found" blocks, and is advisory under an exception;
  - a live record ignores the verification;
  - an old verification trips R6.

## 3. Human actions

- [x] 3.1 In `workbench/gates.py`, add `_case_document(st, doc_id)` and a date parser (YYYY-MM-DD, not future), and use them in `_record_credit_report`.
- [x] 3.2 Add `_record_registry_verification`:
  - required: doc_id, source, checked_date, outcome ("matches supplied details" | "differences found") and details;
  - writes `registry_verification` {basis: manual_verification, source, as_at, outcome, details, document {doc_id, filename, sha256}, recorded_by, recorded_on};
  - is one audited human decision.
- [x] 3.3 Add `_record_consent`:
  - required: doc_id and consent_date;
  - appends one `info_items` entry {info_class: consent, value, source: filename, provider: recorder, as_at, received, confidence: high, doc_id, recorded_by}.
- [x] 3.4 In `workbench/permissions.py`, add `record_registry_verification: ("onboarding_analyst",)` and `record_consent: CASE_OWNERS` to `ACTIONS` and to `PACK_EDITS`.
- [x] 3.5 Tests in `tests/test_workbench_app.py`:
  - required fields, a document not on the case, and a future date are refused;
  - wrong roles are refused (add both actions to `WRONG_ROLE`);
  - a verification survives a rerun;
  - consent unblocks the credit lookup;
  - no `info_items` entry is duplicated after a run plus a consent.

## 4. Agents and skills

- [x] 4.1 In `cpa_agents/tools/entity.py`, make the unavailable lookup message name the manual registry verification by the Onboarding Analyst.
- [x] 4.2 In `cpa_agents/mesh/agents.py`, add `registry_verification` to `narrative_reads` and to the identity agent's extra reads.
- [x] 4.3 Update `cpa_agents/skills/cpa-entity-structure/SKILL.md` (unavailable registry → manual verification by the Onboarding Analyst; resolutions carry over on rerun) and `cpa_agents/skills/cpa-due-diligence-screening/SKILL.md` (a manual verification does not clear `P-0` KYC/AML).

## 5. Workbench UI

- [x] 5.1 In `workbench/frontend/src/components/tabs.tsx` (Evidence tab registry section):
  - when the registry lookup was unavailable, show what is needed and a "Record registry verification" dialog for users allowed `record_registry_verification` (document picker, source, checked date, outcome select, details);
  - show a recorded verification with its source, date, outcome, details, document and recorder.
- [x] 5.2 Information items section: a "Record consent" dialog (document picker, consent date) for users allowed `record_consent`.
- [x] 5.3 Type-check and build the UI (`npx tsc --noEmit`, `npm run build`).

## 6. Architecture records and docs

- [x] 6.1 Regenerate `cpa_agents/ldu/architecture_map.json` with `python -m cpa_agents.ldu.archmap --write`, and confirm the drift test passes.
- [x] 6.2 Update the README:
  - what to do when Companies House is unavailable;
  - Record consent;
  - discrepancy resolutions carry over.
- [ ] 6.3 Update the architecture doc (Claude Doc):
  - section 7 gate table: the R1 rows;
  - section 7 credit reference / registry paragraph: `registry_verification`;
  - roles table: both actions;
  - Agent and tool reference tab: `compare_with_registry`.

  The workflow diagrams are unchanged.

  **Not done:** the Claude Docs connector was disconnected when this change was archived (2026-12-11). Apply these edits when it is available:
  - Section 7.3 gate table, R1 row: append "; the registry lookup was unavailable and no manual registry verification is on file; a manual registry verification recorded differences found (clears under an authorised exception on item `registry/manual_verification`)".
  - Section 7 "Credit reference result" paragraph: add "When the Companies House lookup is unavailable, the Onboarding Analyst records `registry_verification` (basis manual_verification, source, check date, outcome, details, evidence document with SHA-256, recorder) with Record registry verification. It is kept apart from `registry_record`, which every lookup rewrites; R6 ages it from its check date; a live record supersedes it."
  - Section 7.3 R6 row: add "a manual registry verification past the registry validity period".
  - Roles table: new rows "Record a registry verification (registry lookup unavailable; REQ-092)" → Onboarding Analyst, and "Record consent to searches (REQ-012)" → Account Manager, Wholesale Manager.
  - Agent and tool reference tab, `compare_with_registry`: add "keeps the resolution of a discrepancy identical on party ID, field, supplied value, registry value and issue; a changed or new one starts unresolved (also for the company-not-found discrepancy)".
- [x] 6.4 Run the full test suite.

## Workflow follow-up

- On archive, reconcile with the in-flight changes `live-external-api-adapters` and `verified-party-screening`. They modify "Registry comparison", "Credit reference needs consent", "Required fields per decision" and "Public-registry credit check and unavailable mode", which this change deliberately leaves untouched. Fold the `manual` mode wording into the last of those when both are archived.

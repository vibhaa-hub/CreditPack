# Tasks

## 1. Capabilities (CAP-nn)

- [x] 1.1 In AST.md, change every `[DU-nn]` heading to `[CAP-nn] … (Capability nn / P-nn | …)`, and every in-body `[DU-nn]` reference to `[CAP-nn]`. Verify: `grep -n "DU-[0-9]" AST.md` returns nothing.
- [x] 1.2 Rename `cpa_agents/ldu/ast_units.py` to `capabilities.py`. Its parser matches `[CAP-nn]` only, and its docstrings and messages say "capability". Rename `tests/test_ast_units.py` to `test_capabilities.py` and update it. Verify: that test passes, and the parsed AST.md gives `CAP-01`…`CAP-12`.
- [x] 1.3 In `manifest.yaml` and `manifest.py`, rename the field `ast_units` to `capabilities` and the IDs to `CAP-nn`. Loading a manifest that still uses `ast_units` fails with a message naming `capabilities`. Verify: `tests/test_ldu_manifest.py` covers the old field and the scenarios "Unknown AST unit in the manifest" and "AST unit with no LDU" (now using CAP-nn), and passes.
- [x] 1.4 Update `archmap.py`, `impact.py` (including its example proposal in the docstring), `services/adapters.py` and `services/extraction.py` to use `capabilities` and `CAP-nn`. Verify: `tests/test_impact.py` passes with the "Unknown AST unit" scenario using `CAP-13`.

## 2. Naming rules

- [x] 2.1 Add the naming validator to `manifest.py` (design D4): agent names end in `_agent`, LDU names are kebab-case without `agent`, no LDU shares a name with an agent, capability IDs match `CAP-nn`. `Manifest.load` raises, naming each offending entry. Verify: new tests in `tests/test_ldu_manifest.py` for the scenarios "Agent without the suffix", "LDU named like an agent" and "Old capability ID" pass. (These tests fail against the current manifest until groups 3 and 4 land. Write them now and mark them as expected to fail until then, or land groups 2–4 together.)
- [x] 2.2 Have `impact.py` run the same validator on the proposed manifest and report each problem as a conflict that exits non-zero. Verify: a test for the scenario "Agent name breaks the naming rule" passes in `tests/test_impact.py`.

## 3. LDU renames

- [x] 3.1 Rename the nine agent LDUs in `manifest.yaml` (`intake`, `entity`, `evidence`, `master-data`, `due-diligence`, `financial`, `narrative`, `pack`, `post-approval`). Add `LEGACY_LDU_NAMES` to `manifest.py`. Verify: `python -m cpa_agents.ldu run due-diligence` starts and its health check reports `due-diligence`.
- [x] 3.2 Add the startup check for override variables to `limits.py` and call it wherever `check_agents` runs (design D5). Verify: a test sets `CPA_LDU_NARRATIVE_AGENT_MODEL` and gets a startup failure that names `CPA_LDU_NARRATIVE_MODEL`, and a test with `CPA_LDU_NARRATIVE_MODEL` starts normally.
- [x] 3.3 Make the orchestrator refuse to start when `step_jobs` has unfinished rows for an LDU not in the manifest, naming the rows (design, first risk). Verify: a test with an unfinished job for `narrative-agent` fails at startup with that name.
- [x] 3.4 Update the service keys and `run` commands in `docker-compose.yml`, the usage comment in the `Dockerfile`, and docstrings in `serve.py` and `limits.py`. Verify: `docker compose config --services` lists the new names, and `docker compose up -d` brings every LDU to healthy.
- [x] 3.5 Update the LDU names in `tests/test_ldu_*.py`, `tests/test_workbench_app.py` and any other test that names an LDU. Verify: `pytest cpa_app/tests -k ldu` passes.

## 4. Agent renames

- [x] 4.1 In `mesh/agents.py`, rename every agent to `<name>_agent` (dict keys and the `specialist` name). Leave the tool-group and `section` arguments as they are (design D2). Verify: `build()` returns 19 agents whose names all end in `_agent`.
- [x] 4.2 Update the agent references in the graph in `mesh/orchestrator.py`, and the `agents:` and `parallel:` lists in `manifest.yaml`. Verify: `check_agents` passes ("Current mapping is complete"), and `tests/test_mesh.py` passes with the new names.
- [x] 4.3 Add `LEGACY_AGENT_NAMES` to `manifest.py`. Map actors through it in `runs.agents_completed` and `legacy_status`. Verify: a test seeds an audit trail with `agent_complete` for `intake_classifier` and `pack_validation`; run status lists the `_agent` names, and the audit trail still verifies and shows the original names.
- [x] 4.4 Update the stage list in `workbench/frontend/src/pages/CasePage.tsx` to the new agent names. Verify: the frontend builds, and opening a case run before the rename shows the Intake and Validation stages as done.
- [x] 4.5 Update the agent names in the remaining tests (`test_tools.py`, `test_ldu_*`, `test_credit_queries.py`, `test_extract_structured.py`, `test_financial_reconcile.py`, `test_skills.py`, `test_workbench_app.py`, `test_architecture_map.py`, `test_impact.py`). Verify: the full test suite passes.

## 5. Architecture map, docs and specs

- [x] 5.1 Regenerate `cpa_agents/ldu/architecture_map.json`. Verify: the drift test in `tests/test_architecture_map.py` passes, and the map shows `entity_structure_agent` and `document_ingestion_agent` meeting at `evidence_join`.
- [x] 5.2 Update `README.md` (LDU table, Compose commands, `CPA_LDU_*` examples), `ARCHITECTURE.md` and `LLD.md` to the new terms and names. Add a note on renaming the override variables. Verify: the names grep in 6.1 is clean for these files.
- [x] 5.3 Update `.claude/skills/add-agent-or-ldu` (its terms, examples and proposal template) to the new terms and naming rules. Verify: the skill's example proposal passes `impact.py` with no naming conflict.
- [x] 5.4 Update the architecture Claude Doc sections 2, 3.4 and 5.1 and their diagram nodes: "capability" and CAP-nn, the new LDU names and the new agent names. Verify: reading those sections shows no `DU-nn`, `-agent` LDU name or unsuffixed agent name.

## 6. Integration checks

- [x] 6.1 Search the repo for the old LDU names, the old agent names as whole words, and `DU-\d`. Verify: the only hits are the `LEGACY_*` tables, the stored-history test fixtures and `openspec/changes/archive/`.
- [ ] 6.2 Run a sample case end to end in single-process mode and in distributed mode (docker compose) with scripted models. Verify: both reach the same gate result, and the audit trail shows the new agent names.

## Workflow follow-up

- Deploy following the migration plan in design.md: drain runs and the queue, rename the `CPA_LDU_*` variables, deploy all LDUs together.
- Archive the change after review, which syncs the `deployable-units` and `architecture-map` specs.

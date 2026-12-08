# Tasks

## 1. AST unit validation and manifest sources

- [x] 1.1 Add an AST.md parser (`cpa_agents/ldu/ast_units.py`) returning `{DU-id: {name, domain}}` from the `[DU-nn]` headings. The path defaults to `<repo>/AST.md` and can be overridden with `CPA_AST_PATH`. Verify: a unit test parses all 12 DUs (DU-01 to DU-12) with their names and domains.
- [x] 1.2 Add `tests/test_ast_units.py`:
  - every manifest `ast_units` entry is a parsed DU;
  - every parsed DU is served by at least one LDU (active or planned);
  - the failure messages name the LDU and the unit.

  Verify: the test passes on today's manifest, and fails as specified for an injected `DU-13` and for a manifest with `DU-12` removed.
- [x] 1.3 Move tool-module ownership into the manifest (D4):
  - add `tool_modules` and `shared_tools` to agent LDUs, with parser validation;
  - derive `OWNER` and `CROSS_LDU_TOOLS` in `test_ldu_boundaries.py` from the manifest.

  Verify: `pytest tests/test_ldu_boundaries.py tests/test_ldu_manifest.py` passes, and a new manifest test rejects a tool module owned twice or a `shared_tools` entry that isn't a tool in that LDU.
- [x] 1.4 Record each agent's readable keys in `mesh/agents.py` `READS` during `build()` (D2). Verify: a test asserts `READS["entity_structure"]` contains `parties` and `registry_record`, and that the full test suite is unchanged.

## 2. Architecture map generator

- [x] 2.1 Implement the state-access AST visitor (D3):
  - writes via subscript assignment and `append`;
  - reads via `.get`, subscript, `collect` and `collect_dict`;
  - helper calls followed one level deep;
  - the `dynamic_state` flag for non-literal keys.

  Verify: unit tests cover each pattern on small source snippets, including a computed key that is flagged as dynamic.
- [x] 2.2 Implement `cpa_agents/ldu/archmap.py`, building every section in D1: DUs, LDUs, agents, workflows (from `.edges`, with node kinds), tools, state keys (writers, readers, gate), gate rules, human actions, roles, policy and endpoints. Output must be sorted and free of timestamps. Verify: generating twice gives byte-identical output.
- [x] 2.3 Add the CLI: `python -m cpa_agents.ldu.archmap --write` and `--check`. Generate and commit `cpa_agents/ldu/architecture_map.json`. Verify: `--check` exits 0 on a clean tree and 1 after adding a dummy entry to `BY_SPECIALIST`.
- [x] 2.4 Add `tests/test_architecture_map.py`:
  - the drift test: regenerate, compare with the checked-in file, and on failure name the `--write` command;
  - the spec scenarios: the preparation workflow has `entity_structure` and `document_ingestion` branches meeting at `evidence_join`, followed by `merge_evidence` and then `gap_consolidator`; `parties` writers include `record_party` and `compare_with_registry`, reachable from `entity_structure`.

  Verify: pytest passes.

## 3. Impact report

- [x] 3.1 Implement the fork–join concurrency analysis over the map's workflows (D5), with sub-workflows expanded to their agents. Verify:
  - unit tests show `dd_sanctions`, `dd_identity` and `dd_adverse_media` mutually concurrent;
  - `entity_structure` is concurrent with `document_ingestion` and `bureau_external`;
  - `gap_consolidator` is concurrent with nothing;
  - today's map has zero unpartitioned concurrent writes.
- [x] 3.4 Remove the `case_halted` race the check found (D10):
  - derive the halt in `rules.checks.halted()` from open halting hits or the analyst's true-match flag;
  - stop `record_check_result` writing the flag;
  - make gate R3 use `halted()`.

  Verify: `test_check_rules`, `test_gate_rules`, `test_tools` and `test_workbench_app` pass, and `races()` on today's map is empty.
- [x] 3.2 Implement `cpa_agents/ldu/impact.py`:
  - load the proposal YAML (D6) and apply it to the map in memory, inserting new nodes at `place`;
  - run the conflict checks: name clash without `change: true`, unknown DU, agent in two LDUs, tool without an owner, unpartitioned concurrent write;
  - run the overlap checks: shared written keys, shared AST units, same tool name;
  - list touch points from the D7 table.

  Verify: tests cover each spec scenario (overlapping writer on `checks`; touch points for a new agent after `gap_consolidator`; `parties` race on the document branch exits 1; `DU-13` exits 1; overlap-only exits 0).
- [x] 3.3 Add a no-proposal mode that diffs the working-tree map against the checked-in map and runs the same checks, plus `--json` output. Verify: a test with a temporarily modified `BY_SPECIALIST` reports the added tool under changes and touch points. `--json` output parses and has `conflicts`, `overlaps` and `touch_points`.

## 4. Skill and documentation

- [x] 4.1 Write `.claude/skills/add-agent-or-ldu/SKILL.md` (D9):
  - trigger description: adding or changing an agent, LDU or tool;
  - steps: draft proposal YAML in the scratchpad, run impact `--json`, read the code behind overlaps and touch points, revise until there are no conflicts (or justify them), hand off to `openspec-propose` with the report in design Context;
  - an explicit rule never to edit code.

  Verify: the skill appears in the Claude Code skill list, and a dry run on the sample `valuation_check` proposal from design D6 produces a conflict-free report and touch-point list.
- [x] 4.2 Update `cpa_app/README.md` (contributor steps: regenerate the map with `--write`; run impact before adding an agent). Update the architecture Claude Doc's LDU manifest section (the map, `tool_modules` and `shared_tools`, the AST unit rule, the impact command). Verify: the README section exists, and the doc section reads back with the new text.
- [x] 4.3 Run the full suite and `openspec validate architecture-impact-check --strict`. Verify: all tests pass (the 393 existing tests plus the new ones), and validation passes.

## Workflow follow-up

- Archive the change after review, so the `architecture-map` spec and the `deployable-units` delta merge into `openspec/specs/`.
- Once CI exists for this repo, run `python -m cpa_agents.ldu.impact` (no-proposal mode) on pull requests alongside the drift test.

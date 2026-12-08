# Tasks

## 1. Architecture view

- [x] 1.1 Add `cpa_agents/ldu/archview.py` with `render(m, overlay=None) -> str`. It writes the page header, the three linked columns (capabilities | LDUs | agents, planned LDUs greyed) and the detail pane for agents, LDUs and tools (design D3). Verify: a test renders the current map and finds `CAP-05` linked to `financial`, `financial_analysis_agent` under `financial`, and `dd_summary_agent`'s detail with tool group `dd_summary`, `check_register` and the `due_diligence` workflow.
- [x] 1.2 Add the layered workflow layout and SVG drawing: layer by longest path from `__START__`, parallel nodes side by side, condition labels, nested workflows as labelled boxes (design D1). Verify: a test finds `entity_structure_agent` and `document_ingestion_agent` in the same layer of the preparation graph, both with edges to `evidence_join`, and the `submission_gate` edges labelled `pass` and `blocked`.
- [x] 1.3 Add `archmap --html [PATH]` (default `architecture_view.html`) and add `architecture_view*.html` to `.gitignore`. Verify: running the command writes the file, and a test confirms that the output has no `http://` or `https://` reference in `src`/`href`/`url(` and loads no external script, style or font.
- [x] 1.4 Document the view in `cpa_app/README.md` (LDU / architecture map section). Verify: the documented command runs as written from `cpa_app/`, and the page opens in a browser offline.

## 2. Reuse suggestions and reasons

- [x] 2.1 Add `reuse(base, m, changes, prop)` to `impact.py` with the rules in design D5. Add `reuse` to `report()` and a "Reuse" heading to `render()`. Verify: tests for the spec scenarios "Capability already served" (new LDU on `CAP-05` → `financial`), "Tool already writes the key" (`facilities` → `record_facility`) and "Skill for the same capability"; and the exit status is unchanged by reuse alone.
- [x] 2.2 Accept an optional `reason:` on proposal `ldus`, `agents` and `tools`. Warn when an item has candidates and no reason, and carry the reason in its suggestion (design D6). Update `PROPOSAL_HELP` to show the field. Verify: tests for "No reason given" (warning, exit 0) and "Reason given" (no warning, reason shown); and the help example still reports no conflicts.
- [x] 2.3 Update `.claude/skills/add-agent-or-ldu/SKILL.md`: a step after the report that resolves each reuse suggestion (reuse, or add a `reason:`), the hand-off lists those decisions, and a mention of `impact --html` (design D8). Verify: following the skill on the help example produces a proposal with no reuse warnings.

## 3. Overlay view

- [x] 3.1 Make the conflict checks also return the items they involve, and add `conflict_items` (`{kind, name}`) to `report()` with the text output unchanged (design D4). Verify: the existing impact tests pass unchanged, and a new test finds both agents and the state key in `conflict_items` for the race scenario.
- [x] 3.2 Add the overlay to `archview.render`: `added`/`changed`/`removed`/`conflict` classes, a legend and the report panel. Add `impact [proposal] --html PATH`. Verify: tests for the spec scenarios "New agent in a proposal" (the `valuation` LDU and `valuation_check_agent` marked added and linked to their capabilities; the report panel lists reuse and touch points) and "Conflict shown".
- [x] 3.3 Document `impact --html` in the README. Verify: the documented command runs as written against the help example.

## 4. Changes since a git ref

- [x] 4.1 Add `impact --since <ref>`: read the map at the ref via `git show`, rename old fields as needed (`ast_units` → `capabilities`, `DU-nn` → `CAP-nn`, legacy LDU and agent names), and run working-tree mode against it. Refuse to combine it with a proposal. A missing ref or file exits 2 with a message (design D7). Verify: tests for "After the map is regenerated" (an agent added in a temporary manifest compares against a base map from git and is listed as added) and "Unknown ref" (exit 2, no report); and a test upgrades a map written the old way (`ast_units`, `DU-nn`, `<x>-agent` LDUs, unsuffixed agents) to the current map with no differences. (No commit yet contains `architecture_map.json`, so `--since 9a4860c` reports that the map does not exist at that ref and exits 2.)
- [x] 4.2 Document `--since` in the README and the skill's step 1, as the way to see what changed on a branch. Verify: `python -m cpa_agents.ldu.impact --since main` runs as documented.

## 5. Integration

- [x] 5.1 Confirm that nothing runs these checks automatically: no git hook, CI file or `.claude/settings.json` hook is added (spec "Checks run only when asked"). Verify: `git status` shows no hook or CI files, and the full test suite passes.
- [x] 5.2 Update the architecture Claude Doc §4.1 (manifest and impact tooling) with the view, reuse section, `--html` and `--since`. The diagrams are unchanged, as no agents, LDUs or workflows change. Verify: reading §4.1 shows the new commands.

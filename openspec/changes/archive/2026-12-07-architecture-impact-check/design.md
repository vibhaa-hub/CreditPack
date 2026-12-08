# Design

## Context

Facts about the architecture today live in several places, and nothing joins them:
- `ldu/manifest.yaml`: LDUs, agents, `ast_units`, `parallel`.
- `mesh/agents.py`: each agent's skill, tool group and readable state keys. The readable keys are passed to `specialist(...)` and turned into instruction text; they are not kept anywhere else.
- `tools/__init__.py` `BY_SPECIALIST`: tool allow-lists.
- `tests/test_ldu_boundaries.py` `OWNER`: which LDU owns each tool module. This is only a test constant.
- `mesh/orchestrator.py` `build_workflows()`: the graph. ADK `Workflow` objects expose `.edges` as tuples of nodes (agent, function, `JoinNode`, sub-`Workflow`), so the graph can be read from the built objects rather than from parsing source.
- `tools/*.py`: state reads and writes. These use a small set of patterns:
  - `st["k"] = …`
  - `st.get("k")`
  - `append(st, "k", …)`
  - `collect(st, "k")` and `collect_dict(st, "k")`
- `rules/gate.py`: rules R1–R8, which read `state.get("k")`.
- `workbench/permissions.py` `ACTIONS`, `ROLES` and `PACK_EDITS`, and `workbench/app.py` routes (`@app.get/post`).
- `cpa_agents/policy.yaml`.
- `AST.md` at the repo root: DUs as `[DU-nn] Name (… | Domain: …)` headings.

AST.md is not copied into the Docker image, because the Dockerfile copies `cpa_agents`, `workbench` and `samples` only. So anything that reads AST.md runs at development or CI time, never at service startup.

## Goals / Non-Goals

**Goals:**
- One generated, deterministic JSON map of today's architecture, kept honest by a drift test.
- An impact command that answers, before building: what does this overlap with, what would it break, and what must I touch?
- Validation of `ast_units` against AST.md.
- A skill that makes this analysis the standard first step when adding an agent, LDU or tool.

**Non-Goals:**
- Inferring an agent's responsibility from its prompt text. "Duplicate responsibility" is approximated by shared AST units plus overlapping written keys.
- Following state access through helper functions in `rules/`, which take plain dicts. Only tool modules and the gate are scanned.
- Changing runtime behaviour, or adding a startup check that needs AST.md.
- Generating the architecture doc or diagrams from the map. The doc stays hand-written; the map only lists it as a touch point.

## Decisions

### D1. The map is generated from live objects where possible, from source where not
`cpa_agents/ldu/archmap.py` builds the map:

| Section | Source |
|---|---|
| LDUs, AST units, parallel agents | `manifest.get_manifest()` |
| Agents (LDU, skill, tool group, tools, output key) | `mesh.agents.build(llm=<inert stub>)` plus a new registry (D2) |
| Workflows | `orchestrator.build_workflows(...)`: walk `.edges`, naming each node by `.name` (or `__name__` for function nodes) and giving it a kind: agent, function, join or workflow. Sub-workflows are listed as their own workflows. |
| Tool reads and writes | an AST scan of `tools/*.py` per function (D3) |
| Tool ownership | moved from the test constant `OWNER` into the manifest (D4) |
| Gate reads | an AST scan of `rules/gate.py`. Rule IDs come from `RULE_ORDER` plus R7 and R8. |
| Human actions, roles | import `workbench.permissions` |
| Endpoints | an AST scan of `workbench/app.py` decorators, so the app isn't imported (that would need a database) |
| Policy | `policy.yaml` keys, each with `configured: value is not null` |
| DUs | a regex over the AST.md headings: `^\S*\s*\[(DU-\d+)\]\s+(\w+).*Domain:\s*([^)]+)\)` |

The map is written with sorted keys, lists in a defined order and no timestamps, to `cpa_agents/ldu/architecture_map.json`. `python -m cpa_agents.ldu.archmap --write` regenerates it, and `--check` exits 1 on a difference. The default AST.md path is `<repo>/AST.md`, which `CPA_AST_PATH` overrides.

*Alternative:* hand-maintained YAML. Rejected because it drifts, which is the problem being solved.

### D2. Agents' readable keys are recorded where they are declared
`specialist()` already receives `reads`. It will also store them in a module-level `READS: dict[name, tuple]` in `mesh/agents.py`, filled during `build()`. This is the only change to runtime code, and it has no effect on behaviour.

*Alternative:* parse the reads back out of the instruction text. Rejected as brittle.

### D3. State access is found by a small AST visitor; anything it can't resolve is "dynamic"
For each top-level function in a tool module, the visitor records:
- **Writes:** `X["k"] = …` (where `X` is `st`, `S(ctx)`, `tool_context.state`, or any name bound from `S(...)`), and `append(_, "k", …)`.
- **Reads:** `X.get("k")`, `X["k"]` in load context, `collect(_, "k")` and `collect_dict(_, "k")`.
- **Dynamic:** a non-literal key in any of those forms, which sets the tool's `dynamic_state: true` flag.

Calls from one tool to a helper in the same module are followed one level deep, which covers `_save`-style helpers. A write made through `append` by an agent listed in `parallel` is marked `partitioned: true` in the agent-level view, because `wkey` sends it to `<key>@<agent>`.

### D4. Tool-module ownership moves into the manifest
Agent LDUs gain `tool_modules: [entity]` and so on. `test_ldu_boundaries.OWNER` is then derived from the manifest, so the map and the boundary test read one source. The `CROSS_LDU_TOOLS` allow-list moves too, as `shared_tools:` on the owning LDU (for example `due-diligence-agent: shared_tools: [check_register]`).

The manifest parser validates both fields. Every tool module must have exactly one owner; that check already exists as a test and stays one, because it needs the file system.

*Alternative:* leave `OWNER` in the test and have the map import the test module. Rejected because tests are not a source of truth.

### D5. Concurrency for the race check comes from the graph
From each workflow's edges, the impact command computes the fork–join regions: a node fanning out to a tuple, up to the next common `JoinNode`. Two agents are concurrent when they sit on different branches of the same region. A sub-workflow on a branch counts as all its agents. A state key is a **conflict** when two concurrent agents write it and at least one of the writes is not partitioned. Two agents writing the same key one after the other is only an **overlap**.

Checking today's graph is part of the tests, so the map starts with zero conflicts. If one appears, it is a real race that needs fixing or justifying.

### D6. The impact command takes a small YAML proposal, or compares with the checked-in map
`python -m cpa_agents.ldu.impact [proposal.yaml] [--json]`. A proposal has this shape:
```yaml
agents:
  - name: valuation_check
    ldu: valuation-agent           # new or existing
    ast_units: [DU-05]
    skill: cpa-valuation
    tools: [record_valuation, read_table]  # existing tool names or new ones
    reads: [security, documents]
    writes: [valuations, pending_human]
    place: {workflow: preparation, after: financial_analysis}   # or {parallel_with: document_ingestion}
    change: false                  # true = modifying an existing agent of this name
ldus:
  - {name: valuation-agent, kind: agent, status: active, ast_units: [DU-05]}
tools:
  - {name: record_valuation, module: valuation, writes: [valuations]}
```
The command loads the checked-in map, applies the proposal in memory (new nodes are inserted into the edges at `place`), then runs the checks.

Without a proposal, it generates the map from the working tree and reports the difference from the checked-in map, plus the same checks on the new map. That is what a reviewer or CI runs on a branch.

Output has three sections (conflicts, overlaps, touch points), as text by default or as `--json` for the skill. The exit status is 1 when there are conflicts and 0 otherwise.

### D7. Touch points are a fixed table keyed by what changed
A static mapping from change kind to files and doc sections:

| Change | Touch points |
|---|---|
| New agent | `manifest.yaml`, `mesh/agents.py` (build), `tools/__init__.py` (`BY_SPECIALIST`), the skill folder, `orchestrator.py` (place), `test_mesh` scripts, the architecture map, architecture doc sections 2 and 3.4 plus the agent and tool reference |
| New LDU | `manifest.yaml`, `docker-compose.yml`, `ldu/serve.py` if the kind is new, architecture doc section 5.1 |
| New tool | the tool module, `BY_SPECIALIST`, the owning LDU's `tool_modules`, the agent and tool reference |
| Writes a key the gate reads | `rules/gate.py`, `test_gate_rules.py`, architecture doc 7.3 |
| New human gate | `permissions.py`, `workbench/gates.py`, `app.py`, `tabs.tsx`, architecture doc (human steps) |
| New policy parameter | `policy.yaml`, `test_policy.py`, architecture doc 7.4 |
| New AST unit | `AST.md` |

The doc section names match CLAUDE.md's rule, so the skill and CLAUDE.md agree.

### D8. AST unit validation is a test, not a startup check
`tests/test_ast_units.py`:
- every `ast_units` entry in the manifest is a DU parsed from AST.md;
- every parsed DU appears in at least one LDU, active or planned.

It reuses the same parser as the map. Today all of DU-01 to DU-12 are covered, with DU-12 by the planned `telemetry` LDU, so the test passes without manifest edits. The impact command runs the same check on a proposal.

### D9. The skill orchestrates; it never edits code
`.claude/skills/add-agent-or-ldu/SKILL.md` (a Claude Code project skill, not an agent skill under `cpa_agents/skills/`). The skill:
1. Restates the request as a draft proposal YAML in the scratchpad.
2. Runs `python -m cpa_agents.ldu.impact <file> --json`.
3. Reads the code behind each overlap and touch point.
4. Revises placement until there are no conflicts, or explains why a conflict is intended.
5. Hands off to `openspec-propose`, with the report embedded in design.md's Context section.

It ends at planning, matching the OpenSpec planning boundary.

### D10. `case_halted` is no longer written by agents (the race the check found)
The first run of the race check (D5) found one real conflict. `record_check_result` set `st["case_halted"] = True` directly, and three parallel due-diligence agents call it. The value was only ever True, so no update could be lost in practice, but it was an unpartitioned shared write.

The fix: agents stop writing the flag. A halting outcome (`confirmed_match`) already opens a hit, so `rules.checks.halted(state)` derives the halt from any open hit with a halting outcome, or from `case_halted`, which is now set only by an analyst's "true match" disposition in the workbench. The gate's R3 uses `halted()`. Behaviour is unchanged: a confirmed match still halts the case, and clearing it with no other halting hit un-halts it.

*Alternatives:* a declared exemption in the manifest (rejected by the user in favour of fixing the code); a partitioned list merged after the join (more moving parts for the same result).

## Risks / Trade-offs

- [The AST visitor misses state access done through an unusual pattern] → Anything unrecognised that touches state is flagged as dynamic. The drift test means a missed key only makes the report less complete, never wrong about what exists. The visitor is unit-tested on each pattern.
- [The map file is large and churns in diffs] → Stable ordering keeps diffs minimal and readable. Churn is wanted: it makes architecture changes visible in review.
- [Building agents for the map needs ADK installed] → It is already a test dependency. The generator uses the same inert model factory as the tests, with no network calls.
- [Moving `OWNER` into the manifest touches the deployable-units manifest format] → The fields are additive, the parser validates them, and the existing boundary tests keep passing against the derived values.
- [Shared AST units plus shared keys is a weak signal for duplicate responsibility] → It is reported as an overlap (exit 0) for a person to judge, never as a conflict.

## Migration Plan

Additive. Generate the map once and commit it with the code. From then on, every architecture-relevant commit regenerates it, and the drift test enforces that. Roll back by deleting the module, map, tests and skill, and reverting the manifest fields.

## Open Questions

None blocking. Whether CI also runs the impact command on pull requests (beyond the drift test) depends on CI being set up for this repo, which it currently isn't.

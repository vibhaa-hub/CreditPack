# Proposal

## Why

Adding an agent, LDU or tool today is checked only for gross mistakes: startup refuses unassigned agents, and tests catch cross-LDU imports. Nothing records the current architecture in one place a person or model can query. Nothing shows what a new piece would overlap with: the same state keys written, the same AST deployable unit owned, or a race between parallel branches. Nothing lists everything it would touch. The manifest's `ast_units` field is never checked against AST.md, so a typo or an unowned DU goes unnoticed. Without a machine-checked picture of today's system, each addition depends on someone re-reading the code by hand, which is how the name-keyed drift fixed in unique-party-identity crept in.

## What Changes

- **As-is architecture map.** A JSON file, checked in, generated from the code and AST.md. It is the single source of truth for the system as it stands today. It covers:
  - the AST deployable units;
  - the LDUs;
  - the agents, with their LDU, skill, tools, readable state keys and whether they run in parallel;
  - each workflow graph (nodes, edges, fan-outs, joins);
  - each tool's owner and the state keys it reads and writes;
  - for each state key, its writers and readers (the gate included);
  - the gate rules and the state they read;
  - the human actions with their roles;
  - the policy parameters;
  - the workbench endpoints.
- **Drift test.** Regenerating the map must reproduce the checked-in file exactly. Any architecture change therefore shows up as a diff of the map in review, and a stale map fails CI.
- **Impact report command.** It takes a small proposal file describing a new agent, LDU or tool (name, LDU, AST units, tools, state reads and writes, place in the graph), or with no proposal compares the working tree with the checked-in map.
  - It prints overlaps, conflicts and every touch point to change.
  - It exits non-zero on a conflict: a name clash; an unknown or unowned AST unit; an agent in two LDUs; a tool with no owner; or a state key written unpartitioned by two agents that can run at the same time.
- **AST unit validation.** The manifest's `ast_units` must name real DUs from AST.md, and every DU in AST.md must be served by at least one LDU (active or planned).
- **Project skill `add-agent-or-ldu`.** A Claude Code skill. It runs the impact report against the map, reads the affected code, proposes where the new piece belongs (LDU, graph position, tools, state keys, gate and human-gate effects), and writes that up as an OpenSpec change. It never edits code itself.

## Capabilities

### New Capabilities
- `architecture-map`: The as-is architecture map, its drift check, and the impact report for proposed additions.

### Modified Capabilities
- `deployable-units`: The LDU manifest requirement gains validation of AST deployable units (only known units, and every unit covered).

## Impact

- New code in `cpa_app/cpa_agents/ldu/`: a map generator (with a `--write` option) and an impact command.
- New checked-in file: the architecture map JSON next to `manifest.yaml`.
- New tests: map drift, impact report conflict detection, and AST unit validation.
- New project skill: `.claude/skills/add-agent-or-ldu/SKILL.md`.
- Every later architecture change must regenerate the map in the same commit, a new step in the contributor workflow. The README and the architecture doc (LDU manifest section) need to say so.
- No change to runtime behaviour, agents, tools, the gate, the workbench or deployment.

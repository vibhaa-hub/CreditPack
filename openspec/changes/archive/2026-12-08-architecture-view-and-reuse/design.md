# Design

## Context

- `cpa_agents/ldu/archmap.py` generates `architecture_map.json` from the code. The map has these sections: `capabilities`, `ldus`, `agents`, `tools`, `state_keys`, `workflows` (nodes and edges with conditions), `gate`, `human_actions`, `roles`, `policy` and `endpoints`. `--check` fails when the checked-in map is stale, and a test runs it.
- `cpa_agents/ldu/impact.py` has two modes:
  - **proposal:** `apply(base, prop)` merges a proposal YAML into a copy of the map;
  - **working tree:** `diff(base, generate())`.

  `report()` returns changes, conflicts, overlaps, warnings and touch points. `render()` prints them as text. The command exits 1 on conflicts.
- `diff()` already produces field-level changes (`added`, `removed`, `changed` with `fields`). Working-tree mode compares only with the checked-in map, so after `archmap --write` the change list is empty.
- The rename change (`rename-capabilities-ldus-agents`) is not yet archived and modifies requirements in the `architecture-map` spec. This change only adds requirements, so the two do not collide at archive.
- The repo has no CI and no git hooks. The user wants every check run by hand; nothing blocks.

## Goals / Non-Goals

**Goals:**
- One command gives a current picture of capabilities, LDUs, agents, tools and workflows, readable by someone who does not know the code.
- An impact report says what to reuse before what to build.
- "What changed in the architecture on this branch" can be answered at any time.

**Non-Goals:**
- No workbench page and no new endpoint. The view is a file. A workbench page can come later, built on the same renderer.
- No editing in the view: it is read-only.
- No change to how the map is generated, or to the existing conflict rules and exit status.
- No updating of the Claude Doc diagrams from the map; they stay hand-kept under the CLAUDE.md rule.

## Decisions

**D1. A self-contained HTML file, drawn in Python.** A new module, `cpa_agents/ldu/archview.py`, turns a map dict, plus an optional overlay, into one HTML string:
- inline CSS;
- inline SVG for the workflow graphs;
- a small inline script for selection and filtering.

The graph layout is computed in Python: each node goes in a layer by its longest path from `__START__`, nodes in a layer sit side by side, and edges are straight or elbow lines with their condition as a label.
- *Alternatives:* Mermaid, D3 or Cytoscape from a CDN would need a network, and the Docker build has already hit blocked network access. Vendoring one of them adds a large third-party file to review. Graphviz is a system dependency not in the image. The workflows are small (at most ~20 nodes), so a simple layered layout is enough.

**D2. Where the file goes.**
- `archmap --html [PATH]` writes to PATH, default `architecture_view.html` in the current directory.
- `impact <proposal> --html PATH` and `impact --html PATH` write the overlay view.

The file is not checked in, and `architecture_view*.html` is added to `.gitignore`. It is regenerated whenever someone wants a fresh view, so it cannot drift.
- *Alternative:* checking in a generated HTML file would need a second drift test and would make diffs noisy.

**D3. Page layout.**
- **Header:** the map's `about` and the counts.
- **Main panel:** three linked columns: capabilities (ID, name, domain) | LDUs (kind, status, concurrency, model) | agents.
  - Selecting an item highlights everything connected to it in the other columns.
  - Planned LDUs are greyed and labelled "planned".
- **Detail pane** for the selected agent, LDU or tool: skill, tool group, tools (with owning LDU), reads and writes (state keys link to their other readers and writers), and the workflows the agent is in.
- **Below:** one SVG per top-level workflow, with nested workflows drawn as a box labelled with the workflow's name.
- **Overlay mode adds:**
  - a report panel at the top: changes, conflicts, overlaps, reuse, warnings, touch points;
  - CSS classes `added`, `changed`, `removed` (struck through) and `conflict` on nodes and column entries;
  - a legend.

**D4. Overlay data comes from `report()`.** `report()` already returns `changes` as `{kind, name, change}`. Conflicts are strings today. To colour items red, the conflict checks also return the item names they involve: `report()` adds a `conflict_items` list of `{kind, name}`. The text output does not change.
- *Alternative:* parsing names back out of the conflict strings would break whenever a message is reworded.

**D5. Reuse rules** (new `reuse(base, m, changes, prop)` in `impact.py`, from the base map):
- **New agent LDU:** for each capability it serves, the existing active agent LDUs serving the same capability → "LDU `financial` already serves CAP-05".
- **New agent:**
  - existing agents whose `writes` overlap the new agent's `writes` by at least half, as candidates to extend;
  - existing tools that already write each key the new agent writes, when the new agent does not use them;
  - when its skill is new, the skills and tool groups of agents in LDUs serving the same capabilities.
- **New tool:** existing tools with the same `writes` set, or writing any key the new tool writes, in the same LDU first.

Each suggestion is `{item, kind, candidates, why}`. The text output adds a "Reuse" heading between Overlaps and Warnings.
- *Alternative:* fold these into overlaps. Overlaps mean "this collides". Reuse means "this already exists", and keeping them apart keeps overlaps short.

**D6. Reasons.** Proposal entries under `ldus`, `agents` and `tools` take an optional `reason:` string. In `reuse()`:
- an item with candidates and no reason adds a warning: "LDU valuation has reuse candidates and gives no reason";
- an item with a reason carries it in its suggestion.

Warnings never change the exit status. `PROPOSAL_HELP` shows the field.

**D7. `--since <ref>`.** Read the map at the ref with `git show <ref>:cpa_app/cpa_agents/ldu/architecture_map.json`, path relative to the repo root found by `git rev-parse --show-toplevel`. Parse it as the base map, then run working-tree mode against it.
- It cannot be combined with a proposal (argparse refuses).
- A missing ref or file gives a clear message and exit 2, separate from 1 for conflicts.

A map at an old ref may predate the rename (`ast_units`, `DU-nn`). `--since` renames these old fields as it reads, so older refs still compare.
- *Alternative:* regenerate the map from a checkout of the ref. That is slow, needs a worktree and imports old code. The checked-in map is already the record.

**D8. Skill update.** After step 4, `add-agent-or-ldu` reads the Reuse section. For each new item it either changes the proposal to reuse a candidate, or adds a `reason:`. It re-runs until there are no reuse warnings, or until the user accepts them, and reports each decision in the hand-off. The skill can suggest `impact --html` to show the user the proposal visually.

## Risks / Trade-offs

- [Hand-written layout looks poor on larger graphs] → Workflows are small today. The layout is isolated in one function, so a library can replace it later without touching the callers.
- [Reuse rules are noisy] → Thresholds (half the writes) and the same-LDU-first order keep the list short. A test pins the suggestions for the help example.
- [`--since` depends on git being available] → Without git, only `--since` fails, with a message; everything else works.
- [Old maps in git have a different shape] → D7 renames the old fields. A test reads the map from the commit before the rename.
- [Manual-only checks get forgotten] → Accepted by the user. The existing drift test still catches a stale map whenever tests run.

## Migration Plan

Additive only: new flags, a new report section, a new optional proposal field. Rollback is reverting the change. Existing proposal files and scripts that read `--json` keep working, because the new keys `reuse` and `conflict_items` are only added.

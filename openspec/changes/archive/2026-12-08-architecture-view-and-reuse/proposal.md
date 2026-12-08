# Proposal

## Why

The architecture map (`architecture_map.json`) records which capabilities, LDUs and agents exist and how they connect, but it can only be read as JSON. Nobody can see the structure at a glance. The impact report also falls short in two ways. It flags overlaps, but it does not say what a proposal could reuse instead of building new. And after the map is regenerated it cannot say what changed, because it only compares the working tree with the map.

## What Changes

- **Architecture view.** A command writes a single self-contained HTML page from the architecture map. It needs no network and no server. The page shows:
  - capabilities, the LDUs that serve them, and the agents each LDU hosts, as linked columns;
  - for each agent: its tools, the state keys it reads and writes, its skill and tool group, and its place in the workflows;
  - each workflow as a graph.
- **Proposal and change overlay.** The impact command can write the same page with a proposal, or the working-tree changes, drawn on top. New items are green, changed items amber, and items named in a conflict red.
- **Reuse suggestions.** The impact report gains a Reuse section. For each new LDU, agent or tool it names what already exists that could serve instead:
  - an LDU already serving the same capability;
  - tools that already read or write the same state keys;
  - skills and tool groups used for the same capability.

  A proposal can give a reason for building new. A new item that has reuse candidates and no reason is listed as a warning.
- **Changes since a git ref.** The impact command can compare the working tree with the map as it was at a git ref, such as `main` or `HEAD`. It lists added, removed and changed agents, LDUs, tools and capabilities, with the fields that changed. This still works after the map has been regenerated.
- **Manual only.** Everything runs when someone runs it. No git hook, CI step or Claude Code hook is added, and nothing blocks a commit. The impact command keeps its existing exit status: non-zero on conflicts.
- The `add-agent-or-ldu` skill uses the Reuse section: for each new LDU, agent or tool, the proposal either reuses a candidate or states why it builds new.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `architecture-map`: adds the HTML architecture view, the proposal and change overlay, reuse suggestions in the impact report, and a comparison against the map at a git ref.

## Impact

- **Code:**
  - `cpa_agents/ldu/archmap.py`: new `--html` output.
  - New HTML renderer module in `cpa_agents/ldu/`.
  - `cpa_agents/ldu/impact.py`: Reuse section, `reason` field in proposals, `--html`, `--since <ref>`.
- **Tests:** `tests/test_architecture_map.py` and `tests/test_impact.py`.
- **Skill:** `.claude/skills/add-agent-or-ldu/SKILL.md`.
- **Docs:** `cpa_app/README.md`, LDU/architecture-map section; architecture Claude Doc, §4.1 (manifest and impact tooling).
- **Dependencies:** none. The page is plain HTML, CSS and inline SVG, with no external scripts.
- **Runtime:** no change to agents, LDUs, workflows, the store or the workbench.

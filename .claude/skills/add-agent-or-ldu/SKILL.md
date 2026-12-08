---
name: add-agent-or-ldu
description: Plan adding or changing an agent, LDU (least deployable unit), tool, human gate or policy parameter in the CPA app. Checks the proposal against the as-is architecture map (what it could reuse instead, overlaps, conflicts such as races between parallel agents, unknown capabilities, names that break the naming rules, unowned tools, and every touch point), then hands off to an OpenSpec change. Use whenever someone asks to add, split, move or change an agent, LDU, tool, workflow step, LDU or capability, or asks what a new one would affect. Planning only; never edits code.
---

# Add or change an agent, LDU or tool

The as-is architecture is recorded in `cpa_app/cpa_agents/ldu/architecture_map.json`, which is generated from the code and kept current by a drift test. Use it to find what the change overlaps with and what it touches before anything is built.

**Naming.** Three levels, three name patterns; the manifest and the impact report reject anything else:

| Level | Pattern | Example |
|---|---|---|
| Capability (`AST.md`, never deployed itself) | `CAP-nn` | `CAP-05` |
| LDU (a process you deploy and scale) | kebab-case domain, never containing `agent` | `valuation` |
| Agent (runs inside an agent LDU) | snake_case ending in `_agent` | `valuation_check_agent` |

Tool groups (`BY_SPECIALIST` keys) and skill `## Sub-agent:` sections are separate names and keep their own form.

**Planning only.** This skill never edits code, the manifest, skills or the map. It ends by handing off to `openspec-propose`. Implementation starts only when the user asks for the change to be applied.

## Steps

1. **Check that the map is current.** From `cpa_app/`, run:
   ```
   ../venv/Scripts/python -m cpa_agents.ldu.archmap --check
   ```
   (use `python` if the venv is active). If it is stale, tell the user that the working tree has unrecorded architecture changes. Run `../venv/Scripts/python -m cpa_agents.ldu.impact` with no proposal to show what changed, and plan against the current code. To see what the branch has changed in the architecture so far, even after the map was regenerated, run `../venv/Scripts/python -m cpa_agents.ldu.impact --since main`.

2. **Read the relevant parts of the map**, not the whole file:
   - `capabilities` and the `ldus` that serve them;
   - the `agents` near the intended place;
   - the `workflows` that will contain the new node;
   - the `state_keys` the new piece reads or writes;
   - `gate.reads`;
   - `human_actions` and `roles`.

   Use it to pick the LDU (an existing one with the same capability and tool modules, or a new one), the graph position, the tools (reuse before adding), and the state keys.

3. **Draft a proposal YAML** in the scratchpad directory (not the repo). Run `../venv/Scripts/python -m cpa_agents.ldu.impact --help` for the format. In outline:
   ```yaml
   ldus:   [{name, kind, status, capabilities, tool_modules, reason}]   # only new or changed LDUs
   tools:  [{name, module, reads, writes, partitioned, reason}]         # only new tools
   agents: [{name, ldu, capabilities, skill, tools, reads, writes, parallel,
             place: {workflow, after | parallel_with}, change, reason}]
   human_actions: [{name, roles}]
   policy: [parameter names]
   capabilities: [{id, name, domain}]                              # only capabilities being added to AST.md
   ```
   Use `change: true` only when modifying something that already exists. Leave `reason` out on the first run: step 5 decides it.

4. **Run the report:**
   ```
   ../venv/Scripts/python -m cpa_agents.ldu.impact <scratchpad>/proposal.yaml --json
   ```
   Exit status 1 means conflicts.

5. **Read the code behind every overlap and touch point** the report lists, such as the existing writers of a shared state key, or the gate rule that reads a key the new agent writes. Decide for each one:
   - **Conflict:** change the proposal (another position, a partitioned write, an existing LDU, another tool name) and re-run until there are none. Never plan around a conflict silently. If one is genuinely intended, say why and stop for the user's decision.
   - **Overlap:** say whether it is intended (for example, a reader of the same data) or a sign of duplicated responsibility, in which case extending the existing agent may be better.
   - **Reuse:** for each suggestion (an LDU already serving the capability, tools that already write the key, an agent that writes mostly the same keys, skills already used for the capability), read the candidate and either change the proposal to reuse it (put the agent in that LDU, call that tool, extend that agent, use that skill) or add a `reason:` to the new item's entry saying why it must be new. Re-run until no warning says "has reuse candidates and gives no reason", or the user accepts the remaining ones.
   - **Warning** (dynamic state access): read that tool to find the keys the scan could not see.

   To show the user the proposal on a picture of the current architecture (new items green, changed amber, conflicts red), run `../venv/Scripts/python -m cpa_agents.ldu.impact <scratchpad>/proposal.yaml --html <scratchpad>/proposal.html` and give them the file path.

6. **Hand off to `openspec-propose`** with:
   - the request, restated;
   - the final proposal YAML and the impact report (changes, overlaps, reuse, warnings, touch points);
   - each reuse decision: what was reused, or the reason for building new;
   - the placement decision and the alternatives rejected.

   In the change's design.md, put the report in **Context**. Turn every touch point into tasks, including `architecture_map.json` (regenerate with `python -m cpa_agents.ldu.archmap --write`) and the architecture doc sections CLAUDE.md names.

## Rules

- Do not edit code, `manifest.yaml`, `architecture_map.json`, skills, tests or docs in this skill.
- Do not hand-edit `architecture_map.json`, ever. It is regenerated from code.
- A state key written by two agents that can run at the same time must use a partitioned write (`append`/`wkey` in an agent the manifest marks `parallel`), or be redesigned.
- Every capability named must exist in `AST.md`, unless the proposal adds it (and AST.md becomes a touch point).
- Names follow the naming table above: an agent ends in `_agent`, an LDU never contains `agent`, a capability is `CAP-nn`.

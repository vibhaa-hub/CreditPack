# Design

## Context

See proposal.md for why. The constraints below shape how the rename is done:

- **Where the names are defined.** Agent names are set in one place, `specialist(name, …)` calls in `cpa_agents/mesh/agents.py`. From there they flow into ADK (`Agent.name`, `output_key=f"{name}_summary"`), the manifest's `agents:` and `parallel:` lists, the workflow graph in `mesh/orchestrator.py`, and the workbench stage list in `CasePage.tsx`.
- **What is not an agent name.** Tool groups (`BY_SPECIALIST` keys such as `intake_classifier`, `narrative_drafter`, `pack_assembly`) and skill `## Sub-agent:` sections (`dd_summary`, `critic`) are separate names that only partly coincide with agent names.
- **Names already in the database:**
  - `audit_events.actor` is part of the hash-chained event body, so rewriting it would break chain verification.
  - `state_snapshots.agent` holds agent names.
  - `step_jobs` (`ldu`, `agent`), `runs.pending` (values are LDU names) and `ldu_workers.ldu` hold names for work in flight.
  - Session state holds `<agent>_summary` keys and, between a fork and its merge, `<key>@<agent>` partitions.
- **How progress is read.** `runs.agents_completed` and `legacy_status` read `audit_events.actor` directly. The case page uses the result to mark its stages done.
- **AST.md** is in this repo and is parsed by `ast_units.py`, whose regex matches `[DU-nn]` headings. The repo has no schema migration framework.

## Goals / Non-Goals

**Goals:**
- One rename pass that leaves every name in the code, docs and specs following the three rules (`CAP-nn`, domain LDU, `*_agent`).
- Rules enforced at manifest load and in the impact tool, so the confusion cannot come back.
- Existing cases keep a verifiable audit trail and still show correct progress.

**Non-Goals:**
- Renaming tool groups, tools, skills, skill sections, workflows, join or merge nodes, or state keys other than `<agent>_summary`.
- Rewriting stored audit events, snapshots or session state.
- Running old and new names side by side in one deployment.

## Decisions

### D1. Capability IDs change in AST.md itself, with no aliasing
AST.md headings become `[CAP-nn] <Name> (Capability nn / P-nn | Domain: …)`, and in-body references such as `[DU-09]` become `[CAP-09]`. `ast_units.py` is renamed to `capabilities.py`, and its regex matches only `CAP-`. The manifest field `ast_units` becomes `capabilities`. The manifest loader rejects `ast_units` and `DU-nn` with a message giving the new form.
*Alternative considered:* keep `DU-nn` in AST.md and alias it in code. Rejected because AST.md is in this repo and two ID schemes would bring the confusion back.

### D2. Only agent names change; tool groups and skill sections stay
Each `specialist("x", …)` becomes `specialist("x_agent", …)`, and the dict key in `build()` follows. The tool-group argument and `section=` keep their current values, so `BY_SPECIALIST` and the skills do not change. `output_key` follows the agent name automatically.
*Alternative considered:* also rename the tool groups to match. Rejected because tool groups are not agents (`narrative_drafter` serves four agents), and renaming them grows the change without fixing any confusion.

### D3. One table of old names, applied only when reading history
`manifest.py` gets a fixed `LEGACY_AGENT_NAMES = {"intake_classifier": "intake_classifier_agent", …}`, an explicit list of the 19 current names, and `LEGACY_LDU_NAMES` for the 9 renamed LDUs. `runs.agents_completed` and `legacy_status` map actors through the agent table. The audit trail view, replay and chain verification show events exactly as stored.
The table is explicit rather than the rule "append `_agent`" so that it never applies to agents created in the future. It is kept rather than deleted after the upgrade because old cases keep their history permanently.
*Alternative considered:* a data migration that rewrites `actor`. Rejected because it breaks the hash chain, and the chain is the audit control (P-12).

### D4. One naming validator, shared by manifest load and impact
A function in `manifest.py` returns the naming problems in a manifest: agent names, LDU names, name clashes and capability IDs. `Manifest.load` raises if any are found. `impact.py` runs the same function on the proposed manifest and reports each problem as a conflict. The regexes are `^[a-z][a-z0-9_]*_agent$` for agents, `^[a-z][a-z0-9]*(-[a-z0-9]+)*$` without the substring `agent` for LDUs, and `^CAP-\d{2}$` for capabilities.

### D5. Override variables are checked against the manifest at startup
`limits.py` scans the environment for `CPA_LDU_*_(MODEL|CONCURRENCY|MAX_ATTEMPTS)`. Every process runs it at startup next to `check_agents`, and it fails on any name that doesn't match a manifest LDU, using `LEGACY_LDU_NAMES` to suggest the replacement. The variable name is ambiguous where an LDU name contains `_`/`-`, so matching is done by comparing each LDU's encoded prefix rather than by parsing the variable.
*Alternative considered:* a warning only. Rejected because a lost model override changes which model writes credit narratives, and that should not happen without anyone noticing.

### D6. Deployment names follow LDU names
Docker Compose service keys and `command: ["run", <ldu>]` use the new LDU names. The Dockerfile and README usage examples change with them. Worker IDs (`<ldu>@host:pid:…`) and `ldu_workers.ldu` take the new names from new processes. Rows written by old processes expire through the existing heartbeat timeout.

## Risks / Trade-offs

- **[Risk] Work in flight under old names.** Step jobs or runs from before the upgrade would wait for an LDU that no longer exists (status shows "waiting for narrative-agent"). → The migration plan requires no active runs and an empty queue. The orchestrator also refuses to start if `step_jobs` has unfinished rows whose `ldu` is not in the manifest, and names them.
- **[Risk] A run interrupted before the upgrade and resumed after it.** Resume uses ADK session state. The old `<agent>_summary` keys stay in place and are not read by anything, and partitions only exist between a fork and its merge. → Same condition as above: no active or interrupted runs at upgrade time. Re-running an interrupted case after the upgrade starts the workflow again from its current state, as it does today.
- **[Trade-off] Longer agent names.** `nd_management_assessment_agent` (30 characters) fits `audit_events.actor` (200), `state_snapshots.agent` (120) and `step_jobs.agent` (80).
- **[Trade-off] Single-word LDU names** (`intake`, `pack`) do not show their level by case style. → The `_agent` suffix on agents is what tells the two apart. LDUs are only ever named where an LDU is expected (compose, env vars, `ldu=` log labels).
- **[Risk] Missed references.** → After the change, a repo-wide search for the old LDU names, the old agent names as whole words, and `DU-\d` must return only `LEGACY_*` tables, archived OpenSpec changes and the stored-history test fixtures.

## Migration Plan

1. Merge the change. Regenerate `architecture_map.json` as part of it.
2. Before deploying, wait until no run is active or interrupted and `step_jobs` has no unfinished rows. Pause new runs in the workbench.
3. Rename every `CPA_LDU_<OLD>_*` variable in each deployment's environment (D5 refuses to start otherwise).
4. Deploy all LDUs together, using the new Compose service names. Remove the old services (`docker compose up -d --remove-orphans`).
5. Check that each LDU reports its new name in its health check, and that an old case still shows its completed stages.
6. Update the architecture Claude Doc: sections 2, 3.4 and 5.1, and the diagram nodes.

**Rollback:** redeploy the previous image and the previous variable names. Nothing in the database was rewritten. Cases run after the upgrade will show progress under the new agent names, which the old frontend doesn't recognise, so their stages show as not done. Their audit trail stays complete.

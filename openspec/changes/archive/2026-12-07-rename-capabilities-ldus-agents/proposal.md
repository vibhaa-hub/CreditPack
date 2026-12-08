# Proposal

## Why

The architecture has three levels: AST units, LDUs and agents. Their names contradict each other:

- AST units are called "deployable units" (`DU-nn`), but they are business capabilities and are never deployed. The thing that is deployed is the LDU.
- Most LDUs are named `<domain>-agent`, but an LDU is a process that hosts agents, not an agent. For example, `evidence-agent` hosts two agents, and `intake-agent` hosts an agent with a different name.

Readers of the manifest, logs and docs cannot tell the three levels apart. The confusion grows with each agent or LDU that is added.

## What Changes

- **Capabilities.** AST units are renamed to capabilities, and their IDs change from `DU-nn` to `CAP-nn`. This applies in AST.md, the manifest, the architecture map, the impact tool, the specs and the docs. The manifest field `ast_units` becomes `capabilities`. **BREAKING** for any manifest or impact proposal file that uses the old field or IDs.
- **LDU names.** LDUs are named by domain only, with no `-agent` suffix:

  | Old name | New name |
  |---|---|
  | `intake-agent` | `intake` |
  | `entity-agent` | `entity` |
  | `evidence-agent` | `evidence` |
  | `master-data-agent` | `master-data` |
  | `due-diligence-agent` | `due-diligence` |
  | `financial-agent` | `financial` |
  | `narrative-agent` | `narrative` |
  | `pack-agent` | `pack` |
  | `post-approval-agent` | `post-approval` |

  `workbench-ui`, `workbench-api`, `case-orchestrator`, `document-extraction`, `external-adapters`, `review-scheduler` and `telemetry` keep their names. **BREAKING**: the per-LDU override variables change name (`CPA_LDU_NARRATIVE_AGENT_MODEL` becomes `CPA_LDU_NARRATIVE_MODEL`). Docker Compose service names and `run <ldu>` commands change too.
- **Agent names.** Every agent name ends in `_agent`, for example `intake_classifier_agent` and `dd_sanctions_agent`. After this change, the word "agent" appears only in agent names. The state key each agent writes its summary to follows the new name (`<agent>_summary`).
- **Naming rules enforced at manifest load.** Agent names must be snake_case and end in `_agent`. LDU names must be kebab-case and must not contain `agent`. No LDU may share a name with an agent. Capability IDs must match `CAP-nn`.
- **History stays readable.** The audit trail is hash-chained and is never rewritten, so existing cases keep the old agent names in their history. Run status and the workbench case page map old agent names to new ones, so progress still shows correctly for those cases.
- **Deployment.** The upgrade requires that no run is active and the step-job queue is empty. Pending step jobs and run rows store LDU and agent names.

## Capabilities

### New Capabilities
- None.

### Modified Capabilities
- `deployable-units`: The manifest serves capabilities (`CAP-nn`), not AST deployable units. LDU and agent names follow the new naming rules, which the manifest check enforces. Scenarios use the new LDU and agent names.
- `architecture-map`: The map records capabilities instead of AST deployable units. The impact report checks capability IDs and the naming rules. Scenarios use the new agent names.

## Impact

- **AST.md:** headings `[DU-nn]` become `[CAP-nn]`, along with the cross-references in its body.
- **LDU code:** `cpa_agents/ldu/manifest.yaml`, `manifest.py` (naming rules, `capabilities` field), and `ast_units.py`, which is renamed to `capabilities.py`. Also `archmap.py`, `impact.py`, the regenerated `architecture_map.json`, `services/adapters.py`, `services/extraction.py`, `serve.py` and `limits.py` (docstrings).
- **Agents and workflows:** `cpa_agents/mesh/agents.py` (agent names) and `cpa_agents/mesh/orchestrator.py` (graph references). `cpa_agents/tools/__init__.py`, where it keys by agent name. Tool group names in `BY_SPECIALIST` and skill `## Sub-agent:` section names are not agent names and do not change.
- **Run status:** `cpa_agents/ldu/runs.py` maps legacy agent names in `agents_completed`.
- **Frontend:** `workbench/frontend/src/pages/CasePage.tsx` uses the new agent names in its stage list.
- **Deployment files:** `docker-compose.yml` (service names and commands), `Dockerfile` (usage comment) and any deployment that sets `CPA_LDU_*` variables.
- **Docs and specs:** `README.md`, `ARCHITECTURE.md`, `LLD.md`, `openspec/specs/deployable-units` and `openspec/specs/architecture-map`, the `.claude/skills/add-agent-or-ldu` skill, and the architecture Claude Doc (sections 2, 3.4 and 5.1 and their diagrams).
- **Tests:** about 25 test files that use agent names, LDU names or `DU-nn` IDs.
- **Not changed:** audit events, state snapshots and session state already stored. Tool names, tool groups, skills, policy parameters, human gates and roles.

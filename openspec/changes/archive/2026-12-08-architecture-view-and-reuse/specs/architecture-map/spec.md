# Spec Delta

## ADDED Requirements

### Requirement: Architecture view
The system SHALL provide a command that writes the architecture map as one HTML page. The page SHALL show every capability, the LDUs that serve it and the agents each LDU hosts, with links between them. It SHALL be built only from the map, so it shows the same content as the map.

#### Scenario: Capability to agent
- **WHEN** the view is written from the current map
- **THEN** capability `CAP-05` links to LDU `financial`, and LDU `financial` lists `financial_analysis_agent`

#### Scenario: Planned LDU
- **WHEN** the map has an LDU with status planned
- **THEN** the view shows it marked as planned, apart from the active LDUs

### Requirement: Agent detail in the view
For each agent the view SHALL show its LDU, skill, tool group, tools, the state keys it reads and writes, and the workflows it appears in.

#### Scenario: Agent detail
- **WHEN** a reader opens `dd_summary_agent` in the view
- **THEN** it shows LDU `due-diligence`, tool group `dd_summary`, its tools including `check_register`, and the `due_diligence` workflow

### Requirement: Workflow graphs in the view
The view SHALL draw every workflow in the map as a graph of its nodes and edges, with parallel branches side by side and edge conditions labelled.

#### Scenario: Parallel branches
- **WHEN** the view draws the preparation workflow
- **THEN** `entity_structure_agent` and `document_ingestion_agent` appear side by side, both leading to `evidence_join`

### Requirement: The view works offline
The page SHALL be a single file that loads no scripts, styles, fonts or images from anywhere else.

#### Scenario: No network
- **WHEN** the page is opened from disk with no network
- **THEN** it shows the full view, and the file contains no reference to an external URL

### Requirement: Proposal overlay in the view
The impact command SHALL be able to write the view with its result drawn on top, whether for a proposal or for working-tree changes. Added items SHALL be green, changed items amber, and items named in a conflict red. The report text SHALL appear on the page.

#### Scenario: New agent in a proposal
- **WHEN** the impact command writes the view for a proposal that adds `valuation_check_agent` in a new LDU `valuation`
- **THEN** the page shows both in green, connected to the capabilities they name, and lists the report's changes, conflicts, overlaps, reuse suggestions and touch points

#### Scenario: Conflict shown
- **WHEN** the proposal adds an agent that races with an existing agent on an unpartitioned state key
- **THEN** both agents and the state key are shown in red

### Requirement: Reuse suggestions
The impact report SHALL include a Reuse section. For each new LDU, agent or tool it SHALL name the existing items that could serve instead. Reuse suggestions SHALL never be conflicts, and SHALL not change the exit status.

#### Scenario: Capability already served
- **WHEN** a proposal adds a new agent LDU serving `CAP-05`, which LDU `financial` already serves
- **THEN** the Reuse section suggests LDU `financial` for the new LDU's agents

#### Scenario: Tool already writes the key
- **WHEN** a proposal adds a tool that writes state key `facilities`
- **THEN** the Reuse section names the existing tools that write `facilities`

#### Scenario: Skill for the same capability
- **WHEN** a proposed agent names a skill no existing agent uses, and existing agents serving the same capability use other skills
- **THEN** the Reuse section names those skills and tool groups

### Requirement: Reasons for building new
A proposal SHALL be able to give a reason for each new LDU, agent or tool. When a new item has reuse candidates and no reason, the report SHALL list it under warnings. A reason SHALL appear in the report beside its item.

#### Scenario: No reason given
- **WHEN** a proposal adds LDU `valuation` serving `CAP-05`, with no reason
- **THEN** the report warns that `valuation` has reuse candidates and gives no reason, and still exits zero when there are no conflicts

#### Scenario: Reason given
- **WHEN** the same proposal gives the reason "different model and scaling from financial"
- **THEN** the warning is not shown, and the reason is shown with the reuse suggestion

### Requirement: Changes since a git ref
When given a git ref, the impact command SHALL compare the map built from the working tree with the map checked in at that ref. It SHALL report added, removed and changed agents, LDUs, tools and capabilities, with the fields that changed, plus the conflicts, overlaps and touch points as in working-tree mode.

#### Scenario: After the map is regenerated
- **WHEN** an agent was added, the map regenerated, and the command runs with ref `main`
- **THEN** the report lists the agent as added, even though the working tree matches the checked-in map

#### Scenario: Unknown ref
- **WHEN** the ref does not exist, or the map file does not exist at that ref
- **THEN** the command says so and exits non-zero without a report

### Requirement: Checks run only when asked
The view, reuse suggestions and change comparison SHALL run only when someone runs the commands. Nothing SHALL run them on commit, push or edit, and none of them SHALL prevent a commit.

#### Scenario: Commit with architecture changes
- **WHEN** a developer commits a change to `manifest.yaml` without running the impact command
- **THEN** the commit goes ahead, and the existing map drift test still reports the stale map when the tests are run

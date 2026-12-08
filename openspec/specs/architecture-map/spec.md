# architecture-map Specification

## Purpose

Keeps one machine-readable, machine-checked record of the architecture as it stands today, and uses it to show what a proposed agent, LDU or tool would overlap with or change before anyone builds it.

## Requirements

### Requirement: As-is architecture map
The system SHALL keep a checked-in architecture map in JSON, generated from the code, the LDU manifest, the policy file and AST.md. The map SHALL be deterministic: generating it twice from the same code SHALL give byte-identical output, with no timestamps or machine-specific paths.

#### Scenario: Regenerated twice
- **WHEN** the map is generated twice from unchanged code
- **THEN** both outputs are byte-identical

### Requirement: Map covers units, agents and graphs
The map SHALL record:
- every capability (ID, name, domain);
- every LDU (kind, status, capabilities, agents, components);
- every agent (LDU, skill, tool list, readable state keys, output key, whether it runs in parallel);
- every workflow, as nodes (agent, function, join or sub-workflow) and edges in graph order.

#### Scenario: Map reflects the graph
- **WHEN** the map is generated from today's code
- **THEN** the preparation workflow shows `entity_structure_agent` and `document_ingestion_agent` as parallel branches meeting at `evidence_join`, followed by `merge_evidence` and `gap_consolidator_agent`

### Requirement: Map covers tools and state
The map SHALL record every tool with its owning LDU, the agents allowed to use it, and the state keys it reads and writes. For every state key, it SHALL record the writers and the readers, with the gate counted as a reader.

#### Scenario: Map reflects state ownership
- **WHEN** the map is generated from today's code
- **THEN** state key `parties` lists `record_party` and `compare_with_registry` among its writers, and `entity_structure_agent` as the agent that can call them

### Requirement: Map covers governance and interfaces
The map SHALL record:
- the gate rules and the state keys the gate reads;
- every human action, with its allowed roles and whether it edits the pack;
- every policy parameter, and whether it is configured;
- every workbench endpoint, with its method and path.

#### Scenario: Human action roles
- **WHEN** the map is generated from today's code
- **THEN** human action `authorise_pricing` lists only the `pricing_authority` role

### Requirement: State access that cannot be read statically is flagged
When a tool reads or writes state through a key that is not a literal (computed at run time), the map SHALL mark that tool as having dynamic state access rather than omitting the access silently.

#### Scenario: Computed key
- **WHEN** a tool writes state under a key built from a variable
- **THEN** the map lists that tool with dynamic state access, and the impact report shows it as a warning

### Requirement: The map cannot drift from the code
A test SHALL regenerate the map and fail when it differs from the checked-in file. The failure message SHALL name the command that regenerates the map.

#### Scenario: Agent added without regenerating the map
- **WHEN** a developer adds an agent to the code and manifest but does not regenerate the map
- **THEN** the drift test fails, naming the regenerate command

### Requirement: Impact report for a proposed addition
The system SHALL provide a command that takes a proposal describing a new or changed agent, LDU or tool:
- name, LDU and capabilities;
- tools;
- state keys read and written;
- position in a workflow.

It SHALL apply the proposal to the current map and report conflicts, overlaps and touch points.

#### Scenario: Overlapping writer
- **WHEN** a proposed agent writes state key `checks`
- **THEN** the report lists the existing writers of `checks` under overlaps

### Requirement: Impact report lists touch points
The impact report SHALL list every place that must change for the proposal: manifest, agent build, workflow graph, tool allow-list, tool ownership, skill, gate, human actions, policy, workbench, AST.md, architecture doc and map, as applicable.

#### Scenario: Touch points for a new agent
- **WHEN** a new agent is proposed in a new LDU, placed after `gap_consolidator_agent`
- **THEN** the report lists the manifest, agent build, preparation workflow, tool allow-list, skill, map and architecture doc as touch points

### Requirement: Impact report on the working tree
When run with no proposal, the impact command SHALL compare the map generated from the working tree with the checked-in map. It SHALL report the changes, and the conflicts, overlaps and touch points they cause.

#### Scenario: Tool added in the working tree
- **WHEN** a tool is added to an agent's allow-list and the command runs with no proposal
- **THEN** the report lists the added tool under changes and names its touch points

### Requirement: Conflicts fail the impact report
The impact report SHALL exit with a non-zero status when the change would cause any of these:
- a name already in use, unless the change is marked as a change;
- a name that breaks the naming rules for agents, LDUs or capabilities;
- a capability not defined in AST.md;
- an agent in more than one LDU;
- a tool with no owning LDU;
- an unpartitioned state key written by two concurrent agents.

It SHALL exit zero when it finds only overlaps and touch points.

#### Scenario: Unknown AST unit
- **WHEN** a proposal names capability `CAP-13`, which AST.md does not define
- **THEN** the report shows a conflict and exits non-zero

#### Scenario: Agent name breaks the naming rule
- **WHEN** a proposal adds an agent named `valuation` in a new LDU named `valuation-agent`
- **THEN** the report shows a naming conflict for both names and exits non-zero

#### Scenario: Overlap only
- **WHEN** a proposed agent's only issue is that it shares a capability with an existing LDU
- **THEN** the report lists the overlap and exits zero

### Requirement: Concurrent writes are detected from the graph
Two agents SHALL count as concurrent when they sit on different branches between the same fork and join of a workflow. An agent inside a sub-workflow on a branch SHALL count as being on that branch. Writes by agents that run one after the other SHALL be reported as overlaps, not conflicts.

#### Scenario: Race between parallel branches
- **WHEN** a proposed agent is placed on the document branch of the preparation workflow (alongside `document_ingestion_agent`, before `evidence_join`) and writes `parties` without partitioning
- **THEN** the report names `parties`, the proposed agent and `entity_structure_agent` as a conflict, and exits non-zero

#### Scenario: Sequential writers
- **WHEN** a proposed agent placed after `gap_consolidator_agent` writes `info_requests`, which `gap_consolidator_agent` also writes
- **THEN** the report lists it as an overlap, not a conflict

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

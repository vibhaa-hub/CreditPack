# Spec Delta

## Purpose

Keeps one machine-readable, machine-checked record of the architecture as it stands today, and uses it to show what a proposed agent, LDU or tool would overlap with or change before anyone builds it.

## ADDED Requirements

### Requirement: As-is architecture map
The system SHALL keep a checked-in architecture map in JSON, generated from the code, the LDU manifest, the policy file and AST.md. The map SHALL be deterministic: generating it twice from the same code SHALL give byte-identical output, with no timestamps or machine-specific paths.

#### Scenario: Regenerated twice
- **WHEN** the map is generated twice from unchanged code
- **THEN** both outputs are byte-identical

### Requirement: Map covers units, agents and graphs
The map SHALL record:
- every AST deployable unit (ID, name, domain);
- every LDU (kind, status, AST units, agents, components);
- every agent (LDU, skill, tool list, readable state keys, output key, whether it runs in parallel);
- every workflow, as nodes (agent, function, join or sub-workflow) and edges in graph order.

#### Scenario: Map reflects the graph
- **WHEN** the map is generated from today's code
- **THEN** the preparation workflow shows `entity_structure` and `document_ingestion` as parallel branches meeting at `evidence_join`, followed by `merge_evidence` and `gap_consolidator`

### Requirement: Map covers tools and state
The map SHALL record every tool with its owning LDU, the agents allowed to use it, and the state keys it reads and writes. For every state key, it SHALL record the writers and the readers, with the gate counted as a reader.

#### Scenario: Map reflects state ownership
- **WHEN** the map is generated from today's code
- **THEN** state key `parties` lists `record_party` and `compare_with_registry` among its writers, and `entity_structure` as the agent that can call them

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
- name, LDU and AST units;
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
- **WHEN** a new agent is proposed in a new LDU, placed after `gap_consolidator`
- **THEN** the report lists the manifest, agent build, preparation workflow, tool allow-list, skill, map and architecture doc as touch points

### Requirement: Impact report on the working tree
When run with no proposal, the impact command SHALL compare the map generated from the working tree with the checked-in map. It SHALL report the changes, and the conflicts, overlaps and touch points they cause.

#### Scenario: Tool added in the working tree
- **WHEN** a tool is added to an agent's allow-list and the command runs with no proposal
- **THEN** the report lists the added tool under changes and names its touch points

### Requirement: Conflicts fail the impact report
The impact report SHALL exit with a non-zero status when the change would cause any of these:
- a name already in use, unless the change is marked as a change;
- an AST unit not defined in AST.md;
- an agent in more than one LDU;
- a tool with no owning LDU;
- an unpartitioned state key written by two concurrent agents.

It SHALL exit zero when it finds only overlaps and touch points.

#### Scenario: Unknown AST unit
- **WHEN** a proposal names AST unit `DU-13`, which AST.md does not define
- **THEN** the report shows a conflict and exits non-zero

#### Scenario: Overlap only
- **WHEN** a proposed agent's only issue is that it shares an AST unit with an existing LDU
- **THEN** the report lists the overlap and exits zero

### Requirement: Concurrent writes are detected from the graph
Two agents SHALL count as concurrent when they sit on different branches between the same fork and join of a workflow. An agent inside a sub-workflow on a branch SHALL count as being on that branch. Writes by agents that run one after the other SHALL be reported as overlaps, not conflicts.

#### Scenario: Race between parallel branches
- **WHEN** a proposed agent is placed on the document branch of the preparation workflow (alongside `document_ingestion`, before `evidence_join`) and writes `parties` without partitioning
- **THEN** the report names `parties`, the proposed agent and `entity_structure` as a conflict, and exits non-zero

#### Scenario: Sequential writers
- **WHEN** a proposed agent placed after `gap_consolidator` writes `info_requests`, which `gap_consolidator` also writes
- **THEN** the report lists it as an overlap, not a conflict

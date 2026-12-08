# Spec Delta

## MODIFIED Requirements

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

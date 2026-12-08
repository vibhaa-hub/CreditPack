# Spec Delta

## MODIFIED Requirements

### Requirement: LDU manifest
The system SHALL declare every LDU in one manifest. Each entry SHALL give the LDU's name and kind (agent, api, worker or static), the agents or components it contains, the capabilities it serves, and whether it is active or planned. Each LDU SHALL be startable from the shared code base by its manifest name. Every capability named in the manifest SHALL be one defined in AST.md, and every capability defined in AST.md SHALL be served by at least one LDU, active or planned.

#### Scenario: Start an LDU by name
- **WHEN** an operator starts the application with LDU name `due-diligence`
- **THEN** only that LDU's process starts, hosting the four due-diligence agents, and it reports its name and version in its health check

#### Scenario: Planned LDU cannot start
- **WHEN** an operator starts an LDU that the manifest marks as planned
- **THEN** startup fails with a message that the LDU is not yet implemented

#### Scenario: Unknown AST unit in the manifest
- **WHEN** an LDU in the manifest names capability `CAP-13`, which AST.md does not define
- **THEN** the manifest check fails, naming the LDU and the unknown capability

#### Scenario: AST unit with no LDU
- **WHEN** AST.md defines `CAP-12` and no LDU in the manifest names it
- **THEN** the manifest check fails, naming `CAP-12` as unserved

### Requirement: Every agent belongs to exactly one LDU
Every agent the system builds SHALL be assigned to exactly one active LDU of kind agent. The system SHALL refuse to start if any agent is unassigned, assigned twice, or named in the manifest but not built.

#### Scenario: Unassigned agent
- **WHEN** a new agent is added to the agent mesh but not to the manifest
- **THEN** every LDU refuses to start and names the unassigned agent

#### Scenario: Current mapping is complete
- **WHEN** the manifest is checked against the built agents
- **THEN** all 19 current agents are found, each in exactly one LDU, and every agent name ends in `_agent`

### Requirement: An LDU runs only its own agents
An agent LDU SHALL execute steps only for the agents it hosts, and each agent SHALL keep the same tool allow-list and readable state keys it has in single-process mode.

#### Scenario: Step for another LDU
- **WHEN** a step for `nd_critic_agent` is delivered to the `due-diligence` LDU
- **THEN** the LDU rejects the step without running it, and the step stays available to `narrative`

### Requirement: Independent scaling
Each LDU SHALL support any number of replicas without configuration changes to other LDUs. Each dispatched step SHALL be executed by exactly one replica.

#### Scenario: Two due-diligence replicas
- **WHEN** two replicas of `due-diligence` are running and a case dispatches its three parallel screening steps
- **THEN** each step runs exactly once across the replicas, and after the merge the checks list contains all three agents' records

#### Scenario: Scaling one LDU only
- **WHEN** `narrative` is scaled from one to four replicas
- **THEN** no other LDU is restarted or reconfigured

### Requirement: Per-LDU model settings and concurrency limit
Each agent LDU SHALL have its own model setting, which defaults to the global model, and its own limit on concurrent model calls per replica.

#### Scenario: Concurrency limit respected
- **WHEN** an LDU replica with a limit of 2 has 5 steps ready
- **THEN** no more than 2 model calls from that replica are in flight at once, and the rest wait

#### Scenario: Different model per LDU
- **WHEN** the model for `narrative` is set (`CPA_LDU_NARRATIVE_MODEL`) and the model for `intake` is not
- **THEN** narrative agents use the LDU's model and intake uses the global model

### Requirement: Files reachable from every LDU
Uploaded documents SHALL be stored where any replica of any LDU can read them. Document identity, content hash and provenance SHALL be unchanged.

#### Scenario: Upload and read on different hosts
- **WHEN** a document is uploaded through one `workbench-api` replica and read by an `evidence` replica on another host
- **THEN** the agent reads the same bytes, and the provenance recorded for extracted facts names the same document ID

### Requirement: Failure isolation
If an LDU is unavailable, steps for it SHALL wait in the queue. Run status SHALL show which LDU the run is waiting for. Other LDUs and all human actions that are allowed in the current state SHALL keep working.

#### Scenario: Narrative LDU down
- **WHEN** no `narrative` replica is running and a preparation run reaches narrative drafting
- **THEN** the run status shows "waiting for narrative", and the run continues when a replica starts

#### Scenario: Human actions unaffected
- **WHEN** an agent LDU is down
- **THEN** users can still sign in, open cases and record human decisions on cases that are not running

## ADDED Requirements

### Requirement: Names show which level they belong to
The manifest check SHALL reject the manifest when:
- an agent name is not snake_case ending in `_agent`;
- an LDU name is not kebab-case or contains `agent`;
- an LDU shares a name with an agent;
- a capability ID does not match `CAP-nn`.

The rejection SHALL name each offending entry.

#### Scenario: Agent without the suffix
- **WHEN** the manifest assigns an agent named `valuation` to an LDU
- **THEN** the manifest check fails, naming `valuation` and saying that agent names end in `_agent`

#### Scenario: LDU named like an agent
- **WHEN** the manifest declares an LDU named `valuation-agent`
- **THEN** the manifest check fails, naming `valuation-agent` and saying that LDU names do not contain `agent`

#### Scenario: Old capability ID
- **WHEN** an LDU in the manifest names `DU-05`
- **THEN** the manifest check fails, naming `DU-05` and the expected form `CAP-nn`

### Requirement: Override variables name a known LDU
Every process SHALL refuse to start when an environment variable of the form `CPA_LDU_<NAME>_MODEL`, `_CONCURRENCY` or `_MAX_ATTEMPTS` names no LDU in the manifest. The message SHALL name the variable, and if it matches a previous LDU name, the variable to use instead.

#### Scenario: Override left under the old LDU name
- **WHEN** a process starts with `CPA_LDU_NARRATIVE_AGENT_MODEL` set
- **THEN** startup fails, naming `CPA_LDU_NARRATIVE_AGENT_MODEL` and saying to use `CPA_LDU_NARRATIVE_MODEL`

### Requirement: Progress of cases recorded under old agent names
Run status and the case page SHALL report agent steps completed under an agent's previous name as steps of that agent under its current name. Stored audit events SHALL NOT be rewritten.

#### Scenario: Case run before the rename
- **WHEN** a user opens a case whose audit trail records `agent_complete` for `intake_classifier` and `pack_validation`
- **THEN** run status lists `intake_classifier_agent` and `pack_validation_agent` as completed, the case page marks the Intake and Validation stages done, and the audit trail still shows the original names and verifies its hash chain

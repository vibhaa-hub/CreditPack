# Spec Delta

## MODIFIED Requirements

### Requirement: LDU manifest
The system SHALL declare every LDU in one manifest. Each entry SHALL give the LDU's name and kind (agent, api, worker or static), the agents or components it contains, the AST deployable unit it serves, and whether it is active or planned. Each LDU SHALL be startable from the shared code base by its manifest name. Every AST unit named in the manifest SHALL be one defined in AST.md, and every deployable unit defined in AST.md SHALL be served by at least one LDU, active or planned.

#### Scenario: Start an LDU by name
- **WHEN** an operator starts the application with LDU name `due-diligence-agent`
- **THEN** only that LDU's process starts, hosting the four due-diligence agents, and it reports its name and version in its health check

#### Scenario: Planned LDU cannot start
- **WHEN** an operator starts an LDU that the manifest marks as planned
- **THEN** startup fails with a message that the LDU is not yet implemented

#### Scenario: Unknown AST unit in the manifest
- **WHEN** an LDU in the manifest names AST unit `DU-13`, which AST.md does not define
- **THEN** the manifest check fails, naming the LDU and the unknown unit

#### Scenario: AST unit with no LDU
- **WHEN** AST.md defines `DU-12` and no LDU in the manifest names it
- **THEN** the manifest check fails, naming `DU-12` as unserved

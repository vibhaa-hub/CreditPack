## ADDED Requirements

### Requirement: Conditional registry execution order
When both registry activities are conditional the system SHALL finalize registry verification once after party extraction and before screening, independent of model tool order.

#### Scenario: Early or repeated request
- **WHEN** the agent requests registry data before finishing the submission
- **THEN** no provider call occurs until extraction finishes and the system evaluates the final roster against eligible history

#### Scenario: Fully covered screening worker
- **WHEN** every assigned check qualifies for reuse
- **THEN** the system SHALL skip the worker model and audit the coverage while retaining other required work

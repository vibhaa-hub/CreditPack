# Spec Delta

## MODIFIED Requirements

### Requirement: Required fields per decision
Each decision SHALL require its own fields:
- a rationale for a disposition
- the outcome and basis for a CRA
- party ID, check, result, evidence and tool for a manual check; the party ID SHALL be one of the case's parties
- a resolution for a discrepancy or query
- rule, item and reason for an exception
- evidence for a condition
- the two party IDs, the outcome (distinct or merge) and a reason for a possible-duplicate resolution

#### Scenario: Exception without reason
- **WHEN** an exception is submitted without a reason
- **THEN** it is refused with "rule, item and reason are required"

#### Scenario: Manual check for an unknown party
- **WHEN** a manual check is submitted for a party ID that is not on the case
- **THEN** it is refused, naming the case's party IDs

## ADDED Requirements

### Requirement: Possible-duplicate resolution is owner-only
The resolve_duplicate_party action SHALL be allowed only for the case owner's roles. It SHALL be refused for a possible duplicate that is already resolved. Like every human decision, it SHALL be audited before it changes the case.

#### Scenario: Analyst tries to merge
- **WHEN** a financial crime analyst submits a duplicate resolution
- **THEN** the server returns 403 naming the roles that may resolve duplicates, and audits the refusal

#### Scenario: Owner merges
- **WHEN** the case owner merges `P-2` into `P-1` with a reason
- **THEN** a human_decision event records the merge, and only then are `P-2`'s checks and hits moved to `P-1`

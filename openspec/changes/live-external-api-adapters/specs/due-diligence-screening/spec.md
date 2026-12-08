# Spec Delta

## MODIFIED Requirements

### Requirement: Check results need evidence
A check result SHALL record the party, check type, outcome, tool used, evidence reference, performer, date, and — when supplied — the screening list version. A result without evidence SHALL be refused. A manual check SHALL also require a named performer. An FCA regulatory check SHALL be refused while its scope is NOT CONFIGURED.

#### Scenario: Missing evidence
- **WHEN** a sanctions result is recorded with no evidence reference
- **THEN** it is refused with "evidence required"

#### Scenario: FCA scope unset
- **WHEN** an fca_regulatory result is recorded and `fca_regulatory_scope` is null
- **THEN** it is refused as NOT CONFIGURED

#### Scenario: Sanctions list version recorded
- **WHEN** a sanctions result is recorded with a `list_version` from the screening adapter
- **THEN** the stored check record retains that `list_version` alongside its evidence reference and date

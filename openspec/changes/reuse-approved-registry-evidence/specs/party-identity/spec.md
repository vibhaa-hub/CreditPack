## ADDED Requirements

### Requirement: Names-only comparison
When a current name matches a unique approved party in the same role, the system SHALL carry the verified identity as historical evidence only within a confirmed company and show conflicts, omissions and unresolved UBOs for review.

#### Scenario: Names-only comparison
- **WHEN** a current name matches a unique approved party in the same role
- **THEN** carry the verified identity as historical evidence only within a confirmed company and show conflicts, omissions and unresolved UBOs for review.

## MODIFIED Requirements

### Requirement: Registry identifiers come only from a confirmed link
Dealer input SHALL NOT set officer IDs. A registry name or ID requires a verified name and birth month link, an audited analyst resolution or a previously verified link for a unique matching name and roles in a confirmed company. Preserve submitted spellings as aliases.

#### Scenario: Officer ID offered when recording
- **WHEN** a party is recorded with an officer ID
- **THEN** the officer ID is not accepted, and the party has no officer ID

#### Scenario: Officer ID set by a confirmed link
- **WHEN** party `P-1` "A. Director" born 1975-06-14, as the dealer supplied it, matches registry officer CH-OF-1001 with the same name and date of birth 1975-06
- **THEN** the registry comparison sets `P-1`'s officer ID to CH-OF-1001 and marks `P-1`'s official name resolved

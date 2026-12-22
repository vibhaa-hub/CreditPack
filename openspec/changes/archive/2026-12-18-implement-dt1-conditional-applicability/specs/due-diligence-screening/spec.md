## ADDED Requirements

### Requirement: Conditional register coverage
The register SHALL count current eligible evidence once, link to the original result and execute only outstanding checks. New hits and current-case results take precedence. Open hits still block submission.

#### Scenario: Conditional register coverage
- **WHEN** an unchanged party has eligible conditional results
- **THEN** credit those register lines with provenance and run uncovered checks only. Open hits still block.

## MODIFIED Requirements

### Requirement: Mandatory check register
The system SHALL derive the DT-1 register for all active parties (entity plus active directors, shareholders and UBOs, including omitted Companies House active individuals and excluding dismissed non-parties), one line set per party ID. When checks are R or C, each party SHALL have coverage for KYC, AML and sanctions, plus IDV for individuals. When media is R or C, each party SHALL have coverage for adverse media. When cra is R or C, the relationship SHALL have CRA coverage.

#### Scenario: Individual director gets IDV
- **WHEN** checks are marked R and the case has an individual director
- **THEN** the register lists kyc, aml, sanctions and idv for that director

#### Scenario: Corporate shareholder has no IDV
- **WHEN** a shareholder is a company
- **THEN** the register lists kyc, aml and sanctions for it, but not idv

#### Scenario: Namesakes get separate lines
- **WHEN** `P-1` and `P-2` are both named "John Smith"
- **THEN** the register holds a separate set of check lines for `P-1` and for `P-2`

#### Scenario: One person in two roles
- **WHEN** `P-1` is both a director and a shareholder
- **THEN** the register holds one set of check lines for `P-1`

#### Scenario: Companies House active director omitted by dealer still gets checks
- **WHEN** Companies House lists an active director not supplied on the dealer's application
- **THEN** the register includes mandatory check lines (`kyc`, `aml`, `sanctions`, `idv`, `adverse_media`) for that Companies House party

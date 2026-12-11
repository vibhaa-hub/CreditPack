## ADDED Requirements

### Requirement: Registry verification when the registry is unavailable
When the registry lookup was unavailable, R1 SHALL block until a manual registry verification is on file. A manual verification whose outcome is "differences found" SHALL keep an R1 block until an authorised exception covers it. A live registry record SHALL take precedence over a manual verification.

#### Scenario: Registry unavailable and nothing recorded
- **WHEN** the registry record's status is "unavailable" and no manual registry verification is on file
- **THEN** R1 blocks with "registry verification outstanding", and the action is for the Onboarding Analyst to record a manual registry verification with evidence

#### Scenario: Manual verification matches
- **WHEN** the registry record is unavailable and a manual registry verification with outcome "matches supplied details" is on file
- **THEN** no registry verification gap is reported

#### Scenario: Manual verification found differences
- **WHEN** the registry record is unavailable and the manual registry verification's outcome is "differences found"
- **THEN** R1 blocks with "registry differences recorded by the Onboarding Analyst", and the action is to resolve them or record an authorised exception

#### Scenario: Live record retrieved after a manual verification
- **WHEN** a later run retrieves a live registry record for a case that holds a manual registry verification
- **THEN** the gate uses the live record and its discrepancies, and reports no registry verification gap

### Requirement: Registry validity under a manual verification
When the registry record is unavailable and a manual registry verification is on file, R6 SHALL age the registry result from the manual verification's own check date.

#### Scenario: Old manual verification
- **WHEN** registry validity is set to 90 days and the manual registry verification is dated 120 days before the gate runs
- **THEN** R6 blocks with "registry record past validity"

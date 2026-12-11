# Spec Delta

## MODIFIED Requirements

### Requirement: Registry identifiers come only from a confirmed link
Recording a dealer-supplied party SHALL NOT accept a Companies House officer ID. A dealer-supplied party's officer ID and official registry name SHALL be set only by a confirmed registry link (matching name plus date of birth at `YYYY-MM` precision) or by an Onboarding Analyst's audited discrepancy resolution. Any differing dealer-supplied spelling SHALL be preserved as an alias so the comparison and audit trail retain what the dealer supplied.

#### Scenario: Officer ID offered when recording
- **WHEN** a party is recorded with an officer ID
- **THEN** the officer ID is not accepted, and the party has no officer ID

#### Scenario: Officer ID set by a confirmed link
- **WHEN** party `P-1` "A. Director" born 1975-06-14, as the dealer supplied it, matches registry officer CH-OF-1001 with the same name and date of birth 1975-06
- **THEN** the registry comparison sets `P-1`'s officer ID to CH-OF-1001 and marks `P-1`'s official name resolved

## ADDED Requirements

### Requirement: Active registry individuals added to party roster
When the Companies House record lists active directors or active individual beneficial owners (PSCs) who were not matched to any dealer-supplied party, the system SHALL add each omitted active person to the case's party roster with a unique `P-n` ID, `source: "Companies House"`, their official full name, date of birth, nationality, and `name_resolved: true`.

#### Scenario: Omitted active director added for screening
- **WHEN** Companies House lists an active director "Jane Mary Smith" born 1980-04 whom the dealer did not include on the application
- **THEN** "Jane Mary Smith" is added to the case as a new `P-n` party with `name_resolved: true` and an unresolved `"on registry but not supplied"` discrepancy is recorded

### Requirement: Official name resolution state and non-party dismissal
Each party compared against Companies House SHALL track whether its official name is resolved (`name_resolved`), preserve any replaced dealer-supplied spelling in `aliases`, and support being marked inactive (`dismissed`) by an Onboarding Analyst when listed in error so non-parties are excluded from mandatory screening.

#### Scenario: Misspelled dealer name kept as alias after resolution
- **WHEN** party `P-1` supplied as "Robbert Forester" is resolved by an Onboarding Analyst to Companies House officer "Robert Thomas Forrester"
- **THEN** `P-1`'s official name becomes "Robert Thomas Forrester", `"Robbert Forester"` is retained in `P-1`'s `aliases`, and `name_resolved` becomes `true`

#### Scenario: Dismissed non-party excluded from active roster
- **WHEN** an Onboarding Analyst dismisses `P-3` as listed in error with a rationale
- **THEN** `P-3` is marked dismissed in the audit trail and is excluded from mandatory check register lines

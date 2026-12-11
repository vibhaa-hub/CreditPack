## ADDED Requirements

### Requirement: Manual registry verification
The record_registry_verification action SHALL be allowed only for the Onboarding Analyst and SHALL count as a pack edit. It SHALL require one of the case's documents as evidence, a source, a check date in YYYY-MM-DD form that is not in the future, an outcome ("matches supplied details" or "differences found") and details of what was checked. It SHALL be stored apart from the registry record, so a later lookup never replaces it.

#### Scenario: Recorded with evidence
- **WHEN** the Onboarding Analyst records a verification citing an uploaded Companies House extract, source "Companies House web service", dated 2026-12-01, outcome "matches supplied details"
- **THEN** a human_decision event is audited, and the case holds the verification with the document's ID, filename and SHA-256 and the analyst as recorder

#### Scenario: Evidence not on the case
- **WHEN** the verification names a document ID that is not one of the case's documents
- **THEN** it is refused with a message to upload the evidence first

#### Scenario: Wrong role
- **WHEN** an account manager submits a registry verification
- **THEN** the server returns 403 naming the Onboarding Analyst role, and audits the refusal

#### Scenario: Rerun keeps the verification
- **WHEN** preparation is run again and the registry lookup is still unavailable
- **THEN** the recorded manual verification is unchanged

### Requirement: Consent recorded by a person
The record_consent action SHALL be allowed only for the case owner's roles and SHALL count as a pack edit. It SHALL require one of the case's documents as evidence and the date consent was given, in YYYY-MM-DD form and not in the future. It SHALL add one consent information item linked to that document, with the recorder as its provider.

#### Scenario: Consent recorded
- **WHEN** the case owner records consent from the uploaded application form, dated 2026-11-03
- **THEN** one consent information item is added with that document as its source, and a credit-reference lookup is no longer blocked for lack of consent

#### Scenario: Nothing duplicated
- **WHEN** consent is recorded after a preparation run that captured other information items
- **THEN** each earlier information item still appears exactly once

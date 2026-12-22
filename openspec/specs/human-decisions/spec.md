# human-decisions Specification

## Purpose

Makes sure that every decision at a human gate is taken by a signed-in, named person with the right role, after seeing the current evidence, and that it is written to the audit trail before it changes the case.

## Requirements

### Requirement: Signed-in users
Users SHALL be created from the command line with a username, display name, one or more roles and a password of at least 10 characters. Passwords SHALL be stored as salted scrypt hashes. Sign-in SHALL set a signed, HTTP-only cookie that expires after 8 hours. Disabled users SHALL NOT sign in.

#### Scenario: Wrong password
- **WHEN** a sign-in uses the wrong password
- **THEN** it returns 401, and an access_denied event is audited

#### Scenario: Expired cookie
- **WHEN** a request carries a cookie older than 8 hours
- **THEN** the user is treated as not signed in

### Requirement: Role permissions per action
The server SHALL check every action against the roles allowed for it, for example:
- disposition_hit: financial crime analyst only
- resolve_discrepancy: onboarding analyst only (account manager and wholesale manager SHALL NOT be allowed)
- authorise_pricing: pricing authority only
- update_handoff: operations only

A refusal SHALL return the reason and a corrective action, and SHALL be audited as access_denied.

#### Scenario: Wrong role
- **WHEN** an account manager tries to disposition a hit
- **THEN** the server returns 403 with "disposition hit needs the role: Financial Crime Analyst", and audits the refusal

#### Scenario: Account manager or wholesale manager refused on discrepancy resolution
- **WHEN** an account manager or wholesale manager tries to resolve a registry or name discrepancy
- **THEN** the server returns 403 with "resolve discrepancy needs the role: Onboarding Analyst", and audits the refusal as `access_denied`

### Requirement: Separation of duties
The server SHALL enforce three separations:
- Pricing SHALL NOT be authorised by its preparer.
- Submission SHALL be authorised only by the case owner.
- Credit underwriters SHALL NOT perform any action that changes the pack.

Names SHALL be compared ignoring case and any role suffix in brackets.

#### Scenario: Owner name with role suffix
- **WHEN** the case owner is recorded as "Jane Smith (Account Manager)" and Jane Smith authorises submission
- **THEN** she is recognised as the owner

### Requirement: Approval prerequisites must be current
For hit disposition, discrepancy resolution, section review, pricing authorisation and submission authorisation, the client SHALL send the fingerprint of the evidence it showed. If that fingerprint differs from one computed from the current state, the server SHALL refuse the action and audit a process_failure.

#### Scenario: Evidence changed while the dialog was open
- **WHEN** an agent updates the lending request after the pricing dialog opened, and the authority then confirms
- **THEN** the approval is refused with "the information shown has changed since you opened it", and a process_failure is audited

### Requirement: Audit before apply
Each human decision SHALL first be appended to the audit trail as human_decision, with the actor, the state change and a label. Only then SHALL it be applied to the case state. A section changed by the decision SHALL create a new section version.

#### Scenario: Decision recorded
- **WHEN** an analyst dispositions a hit as "false positive" with a rationale
- **THEN** a human_decision event naming the analyst and role is in the audit trail, and the hit has moved from open hits to dispositions

### Requirement: No action during an agent run
Human actions on a case SHALL be refused while an agent run for that case is in progress.

#### Scenario: Act while running
- **WHEN** a user submits an action while preparation is running
- **THEN** the server returns 409 with "An agent run is in progress"

### Requirement: Required fields per decision
Each decision SHALL require its own fields:
- rationale (disposition); outcome and basis (CRA); evidence (condition); rule, item and reason (exception)
- party ID on the case, check, result, evidence and tool (manual check)
- rationale (discrepancy or query), plus for a party discrepancy: (A) CH candidate selection, (B) official full name and documentary evidence ref, or (C) dismissal
- two party IDs, outcome (distinct or merge) and reason (duplicate resolution)

#### Scenario: Exception without reason
- **WHEN** an exception is submitted without a reason
- **THEN** it is refused with "rule, item and reason are required"

#### Scenario: Manual check for an unknown party
- **WHEN** a manual check is submitted for a party ID that is not on the case
- **THEN** it is refused, naming the case's party IDs

#### Scenario: Manual fallback discrepancy resolution without documentary evidence refused
- **WHEN** an Onboarding Analyst submits Mode B (manual identity entry not on Companies House) without a documentary evidence reference or official full name
- **THEN** the server refuses the resolution requiring both the official full name and documentary evidence reference

### Requirement: Possible-duplicate resolution is owner-only
The resolve_duplicate_party action SHALL be allowed only for the case owner's roles. It SHALL be refused for a possible duplicate that is already resolved. Like every human decision, it SHALL be audited before it changes the case.

#### Scenario: Analyst tries to merge
- **WHEN** a financial crime analyst submits a duplicate resolution
- **THEN** the server returns 403 naming the roles that may resolve duplicates, and audits the refusal

#### Scenario: Owner merges
- **WHEN** the case owner merges `P-2` into `P-1` with a reason
- **THEN** a human_decision event records the merge, and only then are `P-2`'s checks and hits moved to `P-1`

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

### Requirement: Unchanged facility
For director changes and periodic reviews only, the accountable owner SHALL be able to confirm unchanged terms against an approved version with an audited reason. An amended request requires fresh independent pricing authorisation.

#### Scenario: Unchanged facility
- **WHEN** a review or director change has unchanged approved terms
- **THEN** allow the case owner to confirm unchanged terms with an audited reason. Any change requires fresh pricing authorisation.

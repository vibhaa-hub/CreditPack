# requirement-applicability Specification

## Purpose
Determine which credit evidence must be collected for each case and party.

## Requirements

### Requirement: Conditional work
For each DT-1 item the system SHALL retain its original marker and evaluate the work needed. Missing, ambiguous or changed evidence requires fresh work. Expired evidence requires refresh. Required items stay fresh and N/A items are excluded. For director-only changes, required screening targets affected persons, with current coverage required for unchanged parties.

#### Scenario: Conditional work
- **WHEN** an activity is conditional
- **THEN** evaluate each item against approved evidence and perform missing or changed work, refresh expired results and reuse only current clear results. Required work stays fresh and N/A work is excluded.


#### Scenario: One new director
- **WHEN** a verified director joins and existing parties have current approved evidence
- **THEN** require the new director's checks and a fresh relationship CRA, retain coverage for unchanged parties, and exclude security

#### Scenario: Periodic review
- **WHEN** IDV remains current but sanctions evidence has expired
- **THEN** refresh sanctions and retain IDV coverage while obtaining fresh CRA, media, financial and security work

#### Scenario: No approval history
- **WHEN** registration cannot be verified or no eligible approval exists
- **THEN** collect fresh evidence for each applicable conditional obligation

### Requirement: Pre-lookup decision
When both entity and parties are conditional, the system SHALL check the approved submitted version before external retrieval and revalidate it through submission.

#### Scenario: Pre-lookup decision
- **WHEN** both entity and parties are conditional
- **THEN** check the approved submitted version before external retrieval and revalidate it through submission.

### Requirement: Fresh director confirmation after expiry
When verification expires or a director change requires a fresh list the system SHALL obtain fresh registry data. It may confirm unchanged directors using the new record only when the active company, unique name, role, officer ID and birth month agree with approved evidence and supplied details.

#### Scenario: New officer ID
- **WHEN** a fresh officer has the approved name but a different identifier
- **THEN** leave a names-only submission unresolved for review


### Requirement: Automated unavailability and approved check precedence
The system SHALL retain automated unavailable attempts in audit history without letting them displace eligible approved evidence in decisions or register status.

#### Scenario: Analyst adopts an official candidate
- **WHEN** the analyst adopts a verified candidate from a targeted refresh and the previously compared roster is intact
- **THEN** re-evaluate the edited party and preserve independent coverage for unchanged parties

#### Scenario: Identity resolved
- **WHEN** only automated unavailable attempts exist and the resolved identity qualifies for current approved reuse
- **THEN** the register credits the approved check and its original date

#### Scenario: Substantive current result
- **WHEN** a manual result, failure or hit exists for the same item
- **THEN** an unavailable attempt cannot cause historical evidence to override the current case

## ADDED Requirements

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

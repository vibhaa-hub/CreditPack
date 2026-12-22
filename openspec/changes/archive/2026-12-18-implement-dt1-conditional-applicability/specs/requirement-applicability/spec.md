## Purpose
Determine which credit evidence must be collected for each case and party.

## ADDED Requirements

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

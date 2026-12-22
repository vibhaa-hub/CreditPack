## ADDED Requirements

### Requirement: Shared verification
When document and entity work finish, the system SHALL run the consent-controlled bureau step with the registry result available.

#### Scenario: Shared verification
- **WHEN** document and entity work finish
- **THEN** run the consent-controlled bureau step with the registry result available.

## MODIFIED Requirements

### Requirement: Three deterministic workflows
The system SHALL provide three workflows. Order, parallelism and routing SHALL be fixed by the workflow graph, not chosen by a model.
- **Preparation:** capture request, intake, entity then diligence in parallel with documents, join, bureau, gaps, lending request, financials, parallel drafts, critic, validation and human review.
- **Submission:** gate check, then transmit or report blocked.
- **Post-approval.**

#### Scenario: Preparation stops for humans
- **WHEN** the preparation workflow finishes validation
- **THEN** it records "awaiting_humans" with the gate status and pending human items, and starts no submission

#### Scenario: Submission routes on the gate
- **WHEN** the submission workflow runs while the gate passes but the owner has not authorised
- **THEN** it takes the "blocked" route, records "submission_blocked", and transmits nothing

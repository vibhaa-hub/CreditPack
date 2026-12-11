# Spec Delta

## MODIFIED Requirements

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

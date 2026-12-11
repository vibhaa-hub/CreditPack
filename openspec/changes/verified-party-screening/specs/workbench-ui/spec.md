# Spec Delta

## MODIFIED Requirements

### Requirement: Case list and queue
The Cases screen SHALL list every case with its ID, dealer, owner, stage, gate status, run state and what it is waiting on. It SHALL have a text search and a stage filter. The My queue screen SHALL list the items waiting on the user's roles across all cases, each linking to the right case tab — including routing unresolved registry and name discrepancies to the Onboarding Analyst role (linking to the Evidence tab).

#### Scenario: Queue for an analyst
- **WHEN** a financial crime analyst opens My queue and a case has an open hit
- **THEN** the item "Disposition ... for party / check" links to that case's Checks tab

#### Scenario: Discrepancy routed to Onboarding Analyst queue
- **WHEN** an onboarding analyst opens My queue and a case has an unresolved Companies House discrepancy
- **THEN** the item "Resolve registry discrepancy: ..." appears in the onboarding analyst's queue and links to that case's Evidence tab

## ADDED Requirements

### Requirement: Three-mode Onboarding Analyst discrepancy resolution dialog
For party/name discrepancies on the Evidence tab, the workbench SHALL show the Resolve action only to an Onboarding Analyst (hiding or denying it for Account Managers and Wholesale Managers) and offer three modes: one-click read-only adoption of a candidate Companies House record (default when candidates exist), manual identity entry requiring a documentary evidence reference (fallback when not on Companies House), or dismissing a non-party with a rationale.

#### Scenario: One-click adoption of Companies House candidate without manual typing
- **WHEN** an Onboarding Analyst opens the Resolve dialog for "Robbert Forester" with candidate "Robert Thomas Forrester (born 1966-02)"
- **THEN** Mode A is selected by default showing the candidate's read-only Companies House attributes, and confirming resolves the party and updates the Checks tab without manual re-typing

#### Scenario: Account Manager sees permission denial on discrepancy resolution
- **WHEN** an Account Manager views an unresolved registry discrepancy on the Evidence tab
- **THEN** no Resolve button is active and the UI explains that only an Onboarding Analyst may resolve registry discrepancies

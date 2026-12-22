## ADDED Requirements

### Requirement: Applicable gaps
The gate SHALL block unresolved obligations and credit valid evidence once per item. An unchanged terms confirmation satisfies both lending request and pricing requirements. N/A activities are excluded.

#### Scenario: Applicable gaps
- **WHEN** a conditional activity is evaluated
- **THEN** block unresolved obligations and count eligible reuse or valid unchanged terms confirmation once. Exclude N/A obligations.

## MODIFIED Requirements

### Requirement: Every gap has a corrective action
Each gap and advisory SHALL carry its rule, its result (BLOCK or ADVISORY), a reason, and the corrective action a person must take.

#### Scenario: Missing pricing authorisation
- **WHEN** pricing has not been authorised and no valid unchanged terms confirmation applies
- **THEN** an R1 gap reads "pricing and terms authorisation missing", with the action "obtain authorisation from the pricing authority"

### Requirement: R1 mandatory items
R1 SHALL block when any of the following is true:
- the checklist is missing
- required information is missing
- a required narrative section is missing or empty
- the lending request or pricing authorisation is missing without valid unchanged terms confirmation
- pricing was authorised by its own preparer
- a registry discrepancy is unresolved
- a possible duplicate party is unresolved

#### Scenario: Pricing authorised by preparer
- **WHEN** the pricing authoriser is the same person as the lending request preparer
- **THEN** R1 blocks with "pricing authorised by its preparer"

#### Scenario: Unresolved possible duplicate
- **WHEN** `P-1` and `P-2` are both named "John Smith" and their possible duplicate is unresolved
- **THEN** R1 blocks with "possible duplicate party: P-1 and P-2 share the name John Smith", and the action is for the case owner to confirm they are different people or merge them

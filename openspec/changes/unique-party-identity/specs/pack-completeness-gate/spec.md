# Spec Delta

## MODIFIED Requirements

### Requirement: R1 mandatory items
R1 SHALL block when any of the following is true:
- the checklist is missing
- required information is missing
- a required narrative section is missing or empty
- the lending request or pricing authorisation is missing
- pricing was authorised by its own preparer
- a registry discrepancy is unresolved
- a possible duplicate party is unresolved

#### Scenario: Pricing authorised by preparer
- **WHEN** the pricing authoriser is the same person as the lending request preparer
- **THEN** R1 blocks with "pricing authorised by its preparer"

#### Scenario: Unresolved possible duplicate
- **WHEN** `P-1` and `P-2` are both named "John Smith" and their possible duplicate is unresolved
- **THEN** R1 blocks with "possible duplicate party: P-1 and P-2 share the name John Smith", and the action is for the case owner to confirm they are different people or merge them

### Requirement: Authorised exceptions
An exception authorised by a pricing authority, financial crime analyst or credit manager SHALL record a rule, an item and a reason. For a check, the item SHALL name the party ID and the check (for example "P-2/kyc"). A matching R2 or R6 gap SHALL then become an advisory that references the exception, and SHALL count towards completeness. An exception for one party SHALL NOT release a namesake's gap.

#### Scenario: Stale item under exception
- **WHEN** an R6 exception is recorded for "financial dated 2024-03-31"
- **THEN** that item appears as an advisory "past validity under authorised exception" and no longer blocks

#### Scenario: Exception is per party ID
- **WHEN** an R2 exception is recorded for "P-1/kyc", and `P-2` with the same name also has KYC outstanding
- **THEN** the KYC gap for `P-1` becomes an advisory and the KYC gap for `P-2` still blocks

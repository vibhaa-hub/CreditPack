# pack-completeness-gate Specification

## Purpose

Decides deterministically whether a pack is complete enough to be authorised for submission. It applies DT-2 rules R1 to R8 and reports every gap at once, each with its corrective action, together with a completeness score.

## Requirements

### Requirement: Gate result and deciding rule
The gate SHALL return BLOCK, ADVISORY or PASS:
- BLOCK if any blocking gap exists or completeness is below 100%. The deciding rule SHALL be the earliest of R1 to R6 among the blocking gaps.
- Otherwise ADVISORY if any advisory exists, with deciding rule R7.
- Otherwise PASS, with deciding rule R8.

Submission SHALL be authorisable only on PASS or ADVISORY.

#### Scenario: Several blocking rules
- **WHEN** a case has an open hit (R3) and a missing lending request (R1)
- **THEN** the result is BLOCK, the deciding rule is R1, and both gaps are listed

#### Scenario: Advisories only
- **WHEN** all mandatory items are complete but the esg section is empty
- **THEN** the result is ADVISORY with deciding rule R7, and submission may be authorised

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

### Requirement: R2 to R6 blocking rules
The gate SHALL block on:
- **R2:** a mandatory check that is outstanding, open or due for re-performance
- **R3:** an undispositioned hit, or a halted case
- **R4:** a section that is unreviewed, contains decision language, or is uncited agent text
- **R5:** a stated ratio that differs from the calculated measure, or an amount that matches no figure in the case
- **R6:** financial information or a registry record past its validity period

#### Scenario: Narrative figure mismatch
- **WHEN** a section states interest cover 4.0 and the calculated value is 3.2
- **THEN** R5 blocks, naming the section and both figures

#### Scenario: Stale statements
- **WHEN** financial statement validity is set to 455 days and the latest statement is 500 days old
- **THEN** R6 blocks with the action "Request updated statements"

### Requirement: Authorised exceptions
An exception authorised by a pricing authority, financial crime analyst or credit manager SHALL record a rule, an item and a reason. For a check, the item SHALL name the party ID and the check (for example "P-2/kyc"). A matching R2 or R6 gap SHALL then become an advisory that references the exception, and SHALL count towards completeness. An exception for one party SHALL NOT release a namesake's gap.

#### Scenario: Stale item under exception
- **WHEN** an R6 exception is recorded for "financial dated 2024-03-31"
- **THEN** that item appears as an advisory "past validity under authorised exception" and no longer blocks

#### Scenario: Exception is per party ID
- **WHEN** an R2 exception is recorded for "P-1/kyc", and `P-2` with the same name also has KYC outstanding
- **THEN** the KYC gap for `P-1` becomes an advisory and the KYC gap for `P-2` still blocks

### Requirement: Unconfigured policy is advisory, not a guess
Where a validity period or the FCA scope is not configured, the gate SHALL raise an R7 advisory naming the missing parameter. It SHALL NOT assume any value.

#### Scenario: Validity unset
- **WHEN** `validity_days.financial_statements` is null
- **THEN** each dated financial item raises the advisory "cannot confirm ... is current: validity NOT CONFIGURED"

### Requirement: Completeness score and policy version
The gate SHALL report CALC-011 completeness, computed as complete mandatory items divided by applicable mandatory items, together with both counts. It SHALL also report the policy version and the as-at date it was evaluated under.

#### Scenario: Partial completeness
- **WHEN** 18 of 20 mandatory items are complete
- **THEN** completeness is 90.00% and the result is BLOCK

### Requirement: Registry verification when the registry is unavailable
When the registry lookup was unavailable, R1 SHALL block until a manual registry verification is on file. A manual verification whose outcome is "differences found" SHALL keep an R1 block until an authorised exception covers it. A live registry record SHALL take precedence over a manual verification.

#### Scenario: Registry unavailable and nothing recorded
- **WHEN** the registry record's status is "unavailable" and no manual registry verification is on file
- **THEN** R1 blocks with "registry verification outstanding", and the action is for the Onboarding Analyst to record a manual registry verification with evidence

#### Scenario: Manual verification matches
- **WHEN** the registry record is unavailable and a manual registry verification with outcome "matches supplied details" is on file
- **THEN** no registry verification gap is reported

#### Scenario: Manual verification found differences
- **WHEN** the registry record is unavailable and the manual registry verification's outcome is "differences found"
- **THEN** R1 blocks with "registry differences recorded by the Onboarding Analyst", and the action is to resolve them or record an authorised exception

#### Scenario: Live record retrieved after a manual verification
- **WHEN** a later run retrieves a live registry record for a case that holds a manual registry verification
- **THEN** the gate uses the live record and its discrepancies, and reports no registry verification gap

### Requirement: Registry validity under a manual verification
When the registry record is unavailable and a manual registry verification is on file, R6 SHALL age the registry result from the manual verification's own check date.

#### Scenario: Old manual verification
- **WHEN** registry validity is set to 90 days and the manual registry verification is dated 120 days before the gate runs
- **THEN** R6 blocks with "registry record past validity"

### Requirement: Applicable gaps
The gate SHALL block unresolved obligations and credit valid evidence once per item. An unchanged terms confirmation satisfies both lending request and pricing requirements. N/A activities are excluded.

#### Scenario: Applicable gaps
- **WHEN** a conditional activity is evaluated
- **THEN** block unresolved obligations and count eligible reuse or valid unchanged terms confirmation once. Exclude N/A obligations.

### Requirement: Revalidate registry evidence
When a prior approval or age limit no longer qualifies, the system SHALL block submission until the registry evidence is refreshed.

#### Scenario: Revalidate registry evidence
- **WHEN** a prior approval or age limit no longer qualifies
- **THEN** block submission until the registry evidence is refreshed.

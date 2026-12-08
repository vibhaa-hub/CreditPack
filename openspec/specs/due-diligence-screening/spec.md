# due-diligence-screening Specification

## Purpose

Makes sure every party to a case receives the KYC, AML, sanctions, identity and adverse media checks its case types require, that check outcomes drive the DT-3 action, and that hits are cleared only by an authorised person.

## Requirements

### Requirement: Mandatory check register
The system SHALL derive the check register from the DT-1 checklist and the case's parties: the entity plus every director, shareholder and UBO, one line set per party ID. When checks are R or C, each party SHALL need KYC, AML and sanctions checks, plus IDV for individuals. When media is R or C, each party SHALL need adverse media. When cra is R or C, the relationship SHALL need a CRA. Each register line SHALL carry the party ID and the party name. Two parties with the same name SHALL each have their own lines.

#### Scenario: Individual director gets IDV
- **WHEN** checks are marked R and the case has an individual director
- **THEN** the register lists kyc, aml, sanctions and idv for that director

#### Scenario: Corporate shareholder has no IDV
- **WHEN** a shareholder is a company
- **THEN** the register lists kyc, aml and sanctions for it, but not idv

#### Scenario: Namesakes get separate lines
- **WHEN** `P-1` and `P-2` are both named "John Smith"
- **THEN** the register holds a separate set of check lines for `P-1` and for `P-2`

#### Scenario: One person in two roles
- **WHEN** `P-1` is both a director and a shareholder
- **THEN** the register holds one set of check lines for `P-1`

### Requirement: Check results need evidence
A check result SHALL record the party ID, check type, outcome, tool used, evidence reference, performer, date, and — when supplied — the screening list version. A result without evidence SHALL be refused. A result for a party ID that is not on the case SHALL be refused, and the refusal SHALL list the valid party IDs with their names. A manual check SHALL also require a named performer. An FCA regulatory check SHALL be refused while its scope is NOT CONFIGURED.

#### Scenario: Missing evidence
- **WHEN** a sanctions result is recorded with no evidence reference
- **THEN** it is refused with "evidence required"

#### Scenario: FCA scope unset
- **WHEN** an fca_regulatory result is recorded and `fca_regulatory_scope` is null
- **THEN** it is refused as NOT CONFIGURED

#### Scenario: Unknown party
- **WHEN** a result is recorded for "Brightway Cars Ltd (registered number 01234567)" or for a party ID that does not exist
- **THEN** it is refused, listing the case's party IDs and names

#### Scenario: Result counts only for its party
- **WHEN** a clear KYC result is recorded for `P-1`, and `P-2` has the same name
- **THEN** the KYC line for `P-1` is complete and the KYC line for `P-2` stays outstanding

#### Scenario: Sanctions list version recorded
- **WHEN** a sanctions result is recorded with a `list_version` from the screening adapter
- **THEN** the stored check record retains that `list_version` alongside its evidence reference and date

### Requirement: DT-3 outcome handling
Each outcome SHALL map to a DT-3 action and case effect:
- clear completes the check
- potential_match opens a hit and holds submission
- confirmed_match opens a hit and halts the case
- unavailable needs a manual alternative with evidence
- expired needs re-performing
- idv_failed keeps the check open

#### Scenario: Potential match opens a hit
- **WHEN** a sanctions check returns potential_match
- **THEN** a hit is added to the open hits and the register line shows "hold"

#### Scenario: Confirmed match halts the case
- **WHEN** a check returns confirmed_match
- **THEN** the case is marked halted

### Requirement: Only humans clear hits
No agent SHALL be able to clear a hit. Agents SHALL only request a disposition, naming the party ID and check. A financial crime analyst SHALL record each disposition, with a rationale, as an audited human decision. An open hit and its disposition SHALL carry the party ID, and a disposition SHALL affect only that party's hit.

#### Scenario: Agent requests disposition
- **WHEN** an agent calls the hit-disposition request for a party
- **THEN** a pending-human item is added and the hit stays open

#### Scenario: Analyst records a true match
- **WHEN** an analyst dispositions a hit as "true match" with a rationale
- **THEN** the hit stays open and the case is halted

#### Scenario: Disposition does not carry over to a namesake
- **WHEN** `P-1` and `P-2` share a name, both have open sanctions hits, and the analyst records "false positive" for `P-1`
- **THEN** the hit for `P-2` stays open

### Requirement: Check expiry forces re-performance
For sanctions, IDV and adverse media, a completed check older than its policy validity period SHALL show "reperform" instead of "complete".

#### Scenario: Expired sanctions screen
- **WHEN** sanctions validity is set to 30 days and the last clear screen is 45 days old
- **THEN** the register line shows "reperform" with the DT-5 action "Re-screen"

### Requirement: CRA recorded by an assessor
The CRA line SHALL be complete only once an onboarding analyst or financial crime analyst has recorded a CRA outcome and its basis.

#### Scenario: CRA outstanding
- **WHEN** the checklist requires a CRA and none is recorded
- **THEN** the CRA line is "outstanding" with the reason "CRA outcome not recorded by the assessor"

### Requirement: Screening receives party identifiers
Sanctions screening and adverse media searches SHALL be requested by party ID. The provider SHALL receive the party's name together with its date of birth, nationality and whether it is an individual or a company, where known. The result SHALL name the party ID and the identifiers that were sent.

#### Scenario: Namesake told apart by date of birth
- **WHEN** a listed person "Hit Test Person" born 1971-03 is on the screening list, and party `P-3` "Hit Test Person" born 1990-07 is screened
- **THEN** the result is clear, and it records that the date of birth was used

#### Scenario: No date of birth
- **WHEN** party `P-3` "Hit Test Person" has no date of birth and the name is on the screening list
- **THEN** the result is potential_match, so an analyst must disposition it

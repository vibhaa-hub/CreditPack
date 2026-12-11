# Spec Delta

## MODIFIED Requirements

### Requirement: Mandatory check register
The system SHALL derive the check register from the DT-1 checklist and all active parties (entity plus active directors, shareholders and UBOs, including omitted Companies House active individuals and excluding dismissed non-parties), one line set per party ID. When checks are R or C, each party SHALL need KYC, AML and sanctions, plus IDV for individuals. When media is R or C, each party SHALL need adverse media. When cra is R or C, the relationship SHALL need a CRA.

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

#### Scenario: Companies House active director omitted by dealer still gets checks
- **WHEN** Companies House lists an active director not supplied on the dealer's application
- **THEN** the register includes mandatory check lines (`kyc`, `aml`, `sanctions`, `idv`, `adverse_media`) for that Companies House party

## ADDED Requirements

### Requirement: UK Sanctions gated behind official name resolution
The system SHALL NOT execute UK Sanctions screening or mark a sanctions check `clear` for any party whose official name is unresolved (`name_resolved: false`). While `name_resolved` is `false`, the check register SHALL report that party's `sanctions` line as open/awaiting official name resolution so the completeness gate blocks submission.

#### Scenario: Unresolved misspelled name blocks sanctions screening
- **WHEN** `P-1` ("Robbert Forester") has `name_resolved: false` pending Companies House discrepancy resolution and `sanctions_screen` is called for `P-1`
- **THEN** `sanctions_screen` refuses to run and the check register shows `P-1/sanctions` awaiting official name resolution rather than `clear`

### Requirement: Immediate screening on name resolution and re-performance on identity edit
When an Onboarding Analyst resolves a party's official name (`name_resolved: true`), the system SHALL immediately run UK Sanctions and Adverse Media screening for that party using its official full name, known aliases, and date of birth without requiring a full preparation re-run. If a party's official name or date of birth changes after a screening check was recorded, that check SHALL move to `reperform`.

#### Scenario: Resolving name triggers immediate sanctions and adverse media checks
- **WHEN** an Onboarding Analyst resolves `P-1` from "Robbert Forester" to official Companies House record "Robert Thomas Forrester" (`1966-02`)
- **THEN** UK Sanctions and Adverse Media checks immediately run and record results for `P-1` using "Robert Thomas Forrester", alias "Robbert Forester", and DOB `1966-02`

#### Scenario: Later identity edit forces re-performance
- **WHEN** `P-1` already has a recorded `clear` sanctions result under an earlier name or DOB and `P-1`'s official name or DOB is subsequently updated
- **THEN** the check register marks `P-1/sanctions` as `reperform`

### Requirement: Entity-only automated KYC and AML while director KYC, AML and IDV stay manual
Agents SHALL NOT record `manual: true` checks, and an agent-recorded `unavailable` check SHALL NEVER appear as `complete · manual`. When the dealer company (`P-0`) is verified `active` on Companies House with no entity discrepancy or insolvency history, the agent SHALL record `P-0` `kyc` and `P-0` `aml` as automated `clear` (`complete`). For all directors and connected parties (`P-1..P-n`), `kyc`, `aml`, and `idv` SHALL remain `open` until a human analyst records a manual check.

#### Scenario: Agent cannot mark unavailable check as complete-manual
- **WHEN** `dd_identity_agent` records an `aml`, `kyc`, or `idv` check as `unavailable` (even if it passes `manual: true` with its agent name)
- **THEN** the stored check is recorded with `manual: false` and the check register displays `open` rather than `complete · manual`

#### Scenario: Active verified company gets automated KYC and AML while directors stay open
- **WHEN** `P-0` is verified `active` on Companies House with matching entity details and no insolvency history, alongside directors `P-1..P-n`
- **THEN** `P-0/kyc` and `P-0/aml` become `complete` (automated), while `kyc`, `aml`, and `idv` for every director `P-1..P-n` remain `open` awaiting manual human verification

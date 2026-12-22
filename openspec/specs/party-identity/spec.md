# party-identity Specification

## Purpose

Gives every party to a case (the dealer entity, directors, shareholders and beneficial owners) one unique identity, so that checks, hits and decisions always attach to the right person or company, never to a name shared by someone else.

## Requirements

### Requirement: Unique party ID
Every party SHALL have a system-assigned party ID that is unique within the case and never reused. The dealer entity SHALL be party `P-0`. Every other party SHALL receive the next free ID (`P-1`, `P-2`, …) when it is first recorded. The ID SHALL NOT be derived from the name.

#### Scenario: Entity is P-0
- **WHEN** a case is registered for a dealer
- **THEN** the dealer entity is party `P-0`, carrying the dealer name and its registered number as company number

#### Scenario: New parties get new IDs
- **WHEN** two directors are recorded, one after the other
- **THEN** they receive `P-1` and `P-2`

### Requirement: Party identifiers and roles
A party SHALL record its name, whether it is an individual or a company, its roles (director, shareholder, UBO; one or more), its ownership percentage where it is a shareholder, and its source. Where the dealer supplies them, it SHALL also record date of birth (year and month), nationality, address and company number (companies). A party without a source SHALL be refused. The dealer entity is always `P-0` and SHALL NOT be recorded as a party.

#### Scenario: One person, two roles
- **WHEN** a person already recorded as a director is recorded as a 60% shareholder, quoting their party ID
- **THEN** the same party ID holds both roles and the 60% ownership, and no new party is created

#### Scenario: Missing source
- **WHEN** a party is recorded without a source
- **THEN** it is refused as unverified

#### Scenario: Dealer entity is not recorded
- **WHEN** an attempt is made to record the dealer itself as a party
- **THEN** it is refused, and the refusal says the dealer is always `P-0`

### Requirement: Identity resolution never relies on name alone
When a party is recorded without a party ID, the system SHALL treat it as an existing party only on a matching company number, or a matching name plus date of birth. A matching name alone SHALL NOT make two records the same party. Names SHALL be compared case-, space- and punctuation-insensitively.

#### Scenario: Same company number
- **WHEN** a corporate shareholder is recorded with a company number already held by `P-2`
- **THEN** the record updates `P-2`

#### Scenario: Same name, different dates of birth
- **WHEN** "John Smith" born 1958-04 exists as `P-1` and "John Smith" born 1989-11 is recorded
- **THEN** the second becomes a new party `P-2`, and no possible duplicate is raised

### Requirement: Conflicting identifiers are refused
An update quoting a party ID SHALL be refused if it carries an identifier (date of birth, officer ID, company number) that differs from one already held by that party. The refusal SHALL name the field and both values.

#### Scenario: Different date of birth on update
- **WHEN** `P-1` holds date of birth 1958-04 and an update for `P-1` supplies 1960-02
- **THEN** it is refused, naming date of birth and both values

### Requirement: Possible duplicates are raised, not merged
When a newly recorded party has the same name as an existing party and no identifier tells them apart, the system SHALL create a separate party and record a possible duplicate naming both party IDs and the shared name. A possible duplicate SHALL stay unresolved until the case owner resolves it.

#### Scenario: Same name, no identifiers
- **WHEN** "John Smith" exists as `P-1` with no date of birth and another "John Smith" is recorded with no party ID or identifiers
- **THEN** the second becomes `P-2`, and an unresolved possible duplicate for `P-1` and `P-2` is recorded

### Requirement: Case owner resolves possible duplicates
Only the case owner SHALL resolve a possible duplicate, as an audited human decision with a reason, either by confirming the parties are different people or by merging them. A merge SHALL keep the lower party ID, combine roles and identifiers, and move every check, hit, disposition and exception of the merged party onto the kept ID. A merge with conflicting identifiers SHALL be refused.

#### Scenario: Confirm distinct
- **WHEN** the case owner confirms `P-1` and `P-2` are different people, with a reason
- **THEN** the possible duplicate is resolved, and both parties keep their IDs and checks

#### Scenario: Merge
- **WHEN** the case owner merges `P-2` into `P-1`
- **THEN** `P-2` no longer exists, and its roles and its recorded checks now belong to `P-1`

#### Scenario: Merge with conflicting date of birth
- **WHEN** `P-1` and `P-2` hold different dates of birth and a merge is requested
- **THEN** the merge is refused, naming the conflicting field

### Requirement: Registry identifiers come only from a confirmed link
Dealer input SHALL NOT set officer IDs. A registry name or ID requires a verified name and birth month link, an audited analyst resolution or a previously verified link for a unique matching name and roles in a confirmed company. Preserve submitted spellings as aliases.

#### Scenario: Officer ID offered when recording
- **WHEN** a party is recorded with an officer ID
- **THEN** the officer ID is not accepted, and the party has no officer ID

#### Scenario: Officer ID set by a confirmed link
- **WHEN** party `P-1` "A. Director" born 1975-06-14, as the dealer supplied it, matches registry officer CH-OF-1001 with the same name and date of birth 1975-06
- **THEN** the registry comparison sets `P-1`'s officer ID to CH-OF-1001 and marks `P-1`'s official name resolved

### Requirement: Active registry individuals added to party roster
When the Companies House record lists active directors or active individual beneficial owners (PSCs) who were not matched to any dealer-supplied party, the system SHALL add each omitted active person to the case's party roster with a unique `P-n` ID, `source: "Companies House"`, their official full name, date of birth, nationality, and `name_resolved: true`.

#### Scenario: Omitted active director added for screening
- **WHEN** Companies House lists an active director "Jane Mary Smith" born 1980-04 whom the dealer did not include on the application
- **THEN** "Jane Mary Smith" is added to the case as a new `P-n` party with `name_resolved: true` and an unresolved `"on registry but not supplied"` discrepancy is recorded

### Requirement: Official name resolution state and non-party dismissal
Each party compared against Companies House SHALL track whether its official name is resolved (`name_resolved`), preserve any replaced dealer-supplied spelling in `aliases`, and support being marked inactive (`dismissed`) by an Onboarding Analyst when listed in error so non-parties are excluded from mandatory screening.

#### Scenario: Misspelled dealer name kept as alias after resolution
- **WHEN** party `P-1` supplied as "Robbert Forester" is resolved by an Onboarding Analyst to Companies House officer "Robert Thomas Forrester"
- **THEN** `P-1`'s official name becomes "Robert Thomas Forrester", `"Robbert Forester"` is retained in `P-1`'s `aliases`, and `name_resolved` becomes `true`

#### Scenario: Dismissed non-party excluded from active roster
- **WHEN** an Onboarding Analyst dismisses `P-3` as listed in error with a rationale
- **THEN** `P-3` is marked dismissed in the audit trail and is excluded from mandatory check register lines

### Requirement: Stable identity
Cross-case identity matching SHALL require unique stable identifiers, matching names, roles and ownership details and matching birth month for individuals. Names alone, unresolved identities and ambiguous matches cannot justify reuse.

#### Scenario: Stable identity
- **WHEN** a director joins
- **THEN** compare unique verified identifiers and identity attributes and require fresh checks for unmatched or changed people.

### Requirement: Names-only comparison
When a current name matches a unique approved party in the same role, the system SHALL carry the verified identity as historical evidence only within a confirmed company and show conflicts, omissions and unresolved UBOs for review.

#### Scenario: Names-only comparison
- **WHEN** a current name matches a unique approved party in the same role
- **THEN** carry the verified identity as historical evidence only within a confirmed company and show conflicts, omissions and unresolved UBOs for review.

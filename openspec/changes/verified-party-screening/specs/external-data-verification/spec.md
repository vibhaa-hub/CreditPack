# Spec Delta

## MODIFIED Requirements

### Requirement: Live company registry lookup
The system SHALL retrieve company profile, all pages of active directors and beneficial owners (PSCs), charges, and insolvency status from the UK Companies House Public Data API by registered number, normalising officer and PSC names to forename-first order, extracting officer and individual PSC identifiers, dates of birth (`YYYY-MM`), and nationalities where published, and recording the live provider name and retrieval date.

#### Scenario: Active UK company found
- **WHEN** a lookup is performed for a valid active UK company number with a configured Companies House API key
- **THEN** the returned record contains the official company name, status, registered address, legal form, normalised active director records (with officer ID, `YYYY-MM` date of birth, and nationality where published), active PSC owners (with PSC ID, `YYYY-MM` date of birth, and nationality for individual PSCs), and the provider `"Companies House"`

#### Scenario: Officer name normalised from surname-first format
- **WHEN** Companies House returns an active director named `"SMITH, Jane Mary"`
- **THEN** the normalised registry director list records `"Jane Mary Smith"` so name comparison against dealer-supplied parties succeeds

#### Scenario: Resigned director excluded from active list
- **WHEN** Companies House lists an officer with a resignation date alongside active directors
- **THEN** only active directors without a resignation date appear in the active directors comparison list

#### Scenario: Officers and PSCs paginated beyond 100 entries
- **WHEN** a company has more than 100 historical officer or PSC records on Companies House across multiple pages
- **THEN** the lookup paginates until all pages are retrieved so active directors and active PSCs on later pages are included

#### Scenario: Company not found on live registry raises blocking discrepancy
- **WHEN** Companies House responds HTTP 404 (`not_found`) for a supplied registered number
- **THEN** the registry record is marked `not_found` and an unresolved blocking registry discrepancy is recorded

### Requirement: UK Sanctions List screening with cached list version
The system SHALL screen entity and individual names and aliases against the GOV.UK UK Sanctions List using a cached index of primary names, aliases, individual dates of birth, nationalities, and designation type (`Individual` vs `Entity`). Screening SHALL filter by party type, rule out matches whose date of birth conflicts at the finest shared precision, and return the outcome, official `list_version`, and matched target details (including listed DOBs and nationalities).

#### Scenario: Designated target or alias matched
- **WHEN** a screened party name or alias matches a designated target of the same party type on the UK Sanctions List and no conflicting date of birth rules it out
- **THEN** the screening returns `potential_match`, the official `list_version`, and matched target reference details (including any listed dates of birth and nationalities) for human disposition

#### Scenario: Namesake ruled out by conflicting date of birth
- **WHEN** an individual born `1966-02` matches the name of an individual target on the UK Sanctions List whose only listed date of birth is `15/11/1984`
- **THEN** the screening rules out the target and returns `clear` with `matched_on` noting that the date of birth differs

#### Scenario: Individual does not match corporate entity designation
- **WHEN** an individual party is screened and the only similar name on the UK Sanctions List is designated as an `Entity`
- **THEN** the `Entity` designation is excluded and the individual is not flagged for that corporate entry

#### Scenario: Unlisted party screened
- **WHEN** a screened party name does not match any target or alias on the UK Sanctions List
- **THEN** the screening returns `clear` together with the official `list_version` and screening date

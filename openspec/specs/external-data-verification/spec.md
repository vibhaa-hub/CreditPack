# external-data-verification Specification

## Purpose

Verifies dealer entities and connected parties against authoritative UK public data sources (Companies House, UK Sanctions List, public adverse-media notices, and public-registry credit indicators) without paid API subscriptions, degrading safely to unavailable when unconfigured or unreachable.

## Requirements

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

### Requirement: Public adverse-media and disqualification screening
The system SHALL search public UK risk sources — Companies House disqualified officers, *The Gazette* insolvency and winding-up notices, and public news risk feeds — for each screened party, returning `potential_match` with searched sources and hit references whenever an adverse notice or risk article is found.

#### Scenario: Disqualified officer or winding-up notice found
- **WHEN** a screened individual or company appears in disqualified-officer records, *The Gazette* insolvency notices, or risk-filtered news results
- **THEN** the search returns `potential_match` with `sources_searched` and structured per-source hits containing the source name, headline or notice title, and clickable URL when available

#### Scenario: Multi-source adverse match
- **WHEN** a screened party matches both a Google News UK RSS risk article and a *The Gazette* insolvency notice
- **THEN** the search returns `potential_match` with structured hits for both sources, preserving the Google News headline and URL alongside the Gazette source and notice citation

#### Scenario: No public adverse findings
- **WHEN** none of the queried public sources return an adverse hit for the party
- **THEN** the search returns `clear` with the list of real public sources searched

### Requirement: Public-registry credit check and unavailable mode
When dealer consent is on file, the system SHALL support a zero-cost public-registry credit check combining Companies House charges, insolvency history, and overdue filing indicators with *The Gazette* insolvency notices, clearly attributed as public registry indicators rather than a commercial credit bureau score, and SHALL also support an `unavailable` mode requiring manual evidence.

#### Scenario: Public-registry credit indicators retrieved
- **WHEN** consent is on file, public-proxy mode is active, and Companies House data is available for the dealer
- **THEN** the credit check returns structured public credit-health indicators (charges count, insolvency flag, overdue accounts/filings status, Gazette notice count), provider attribution `"UK Public Registry Indicators (Companies House / The Gazette)"`, and verification source references or URLs for manual review

#### Scenario: Credit reference configured as manual-only
- **WHEN** consent is on file and credit-reference mode is set to `unavailable`
- **THEN** the lookup returns status `unavailable` and prompts for a manual credit report with evidence

### Requirement: Safe unavailable fallback on missing credentials or source outage
When an external API key is unset or an upstream public source times out, returns an HTTP error, or cannot be reached without a usable local cache, the system SHALL return `unavailable` without crashing the run or blocking application startup.

#### Scenario: Companies House key unset
- **WHEN** `COMPANIES_HOUSE_API_KEY` is blank and a registry lookup runs
- **THEN** the lookup returns status `unavailable` and records that a manual alternative with evidence is needed

#### Scenario: Sanctions feed unreachable with no cached index
- **WHEN** no cached UK Sanctions List index exists and the GOV.UK download fails or times out
- **THEN** the sanctions lookup returns `unavailable` so the check remains open for manual screening with evidence

### Requirement: Credit reference source is configurable
The credit reference source SHALL be set by configuration. `public_proxy`, the default, SHALL use the public-registry indicators. `manual` SHALL perform no lookup and expect an uploaded credit report; `unavailable` SHALL mean the same. Any other value SHALL be treated as `manual`, never as a lookup.

#### Scenario: Manual mode
- **WHEN** the mode is `manual` and consent is on file
- **THEN** no lookup is performed, and the response asks for the credit report to be uploaded and recorded

#### Scenario: Mistyped mode
- **WHEN** the mode is set to an unrecognised value such as "experain"
- **THEN** no lookup is performed, and the reason names the unknown mode

### Requirement: Uploaded credit report as the credit reference result
A case owner or Onboarding Analyst SHALL be able to record one of the case's documents as the credit report. They SHALL give its provider, report date (YYYY-MM-DD, not in the future) and result. It SHALL then become the credit reference result, linked to the document. A later lookup SHALL NOT replace it, and its validity SHALL count from the report date.

#### Scenario: Report recorded
- **WHEN** the case owner records an uploaded Experian report dated 2026-11-30 with its result
- **THEN** the credit reference result shows provider Experian, as-at 2026-11-30, the document and the recorder

#### Scenario: Lookup after a recorded report
- **WHEN** preparation runs again in `public_proxy` mode after a credit report was recorded
- **THEN** the recorded report is kept and is not replaced by public-registry indicators

### Requirement: Credit decision reference kept apart
The reference recorded with the credit outcome SHALL be stored apart from the credit reference result, so recording the outcome never changes the evidence the gate assessed.

#### Scenario: Outcome recorded
- **WHEN** the credit underwriter records outcome "approved with conditions" with reference "CR-1"
- **THEN** the case shows reference CR-1 with the outcome, and the credit reference result is unchanged

### Requirement: Relationship checks
A conditional CRA SHALL require fresh assessment when the party roster changes, a prior assessment lacks its assessor, date or basis, or its outcome is high risk. A required CRA always requires a current assessment.

#### Scenario: Relationship checks
- **WHEN** CRA is conditional
- **THEN** reuse only valid same-relationship evidence and require fresh CRA for changed scope.

### Requirement: Public proxy sharing
When eligible registry data already exists, the system SHALL share it with the public proxy while retaining its original date and independently refreshing required risk data.

#### Scenario: Public proxy sharing
- **WHEN** eligible registry data already exists
- **THEN** share it with the public proxy while retaining its original date and independently refreshing required risk data.

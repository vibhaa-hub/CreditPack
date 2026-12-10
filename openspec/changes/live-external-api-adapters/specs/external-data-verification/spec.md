# Spec Delta

## MODIFIED Requirements

### Requirement: Live company registry lookup
The system SHALL retrieve company profile, active directors, beneficial owners (PSCs), charges, and insolvency status from the UK Companies House Public Data API by registered number, normalising officer names to forename-first order and recording the live provider name and retrieval date.

#### Scenario: Active UK company found
- **WHEN** a lookup is performed for a valid active UK company number with a configured Companies House API key
- **THEN** the returned record contains the official company name, status, registered address, legal form, normalised active director names, active PSC owners, the provider `"Companies House"`, and a direct Companies House verification URL for that company number

#### Scenario: Officer name normalised from surname-first format
- **WHEN** Companies House returns an active director named `"SMITH, Jane Mary"`
- **THEN** the normalised registry director list records `"Jane Mary Smith"` so name comparison against dealer-supplied parties succeeds

#### Scenario: Resigned director excluded from active list
- **WHEN** Companies House lists an officer with a resignation date alongside active directors
- **THEN** only active directors without a resignation date appear in the active directors comparison list

#### Scenario: Company not found on live registry raises blocking discrepancy
- **WHEN** Companies House responds HTTP 404 (`not_found`) for a supplied registered number
- **THEN** the registry record is marked `not_found` and an unresolved blocking registry discrepancy is recorded for the case owner

### Requirement: UK Sanctions List screening with cached list version
The system SHALL screen entity and individual names against the official GOV.UK UK Sanctions List (primary names and aliases) using a locally cached index refreshed on a configurable interval, returning the outcome, the official list publication version, and matched target details.

#### Scenario: Designated target or alias matched
- **WHEN** a screened party name matches a designated target or alias on the UK Sanctions List
- **THEN** the screening returns `potential_match`, the official `list_version`, and structured matched target citations (including target ID, matched name, and regime) for human disposition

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

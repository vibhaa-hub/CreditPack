# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

### Requirement: Structured source evidence preserved for hits and checks
Check results and open hits from automated screening SHALL retain structured per-source evidence items (source name, headline or record title, clickable URL when available, and citation details) alongside the list of sources searched, without losing URLs or source provenance to free-text summarisation.

#### Scenario: News hit preserves headline and URL
- **WHEN** an adverse media search finds a matching article on Google News UK RSS and the check result is recorded
- **THEN** the stored check record, check register entry, and open hit retain the source name, article headline, and clickable article URL

#### Scenario: Multi-source hit preserves every contributing source
- **WHEN** an adverse media search finds matches on both Google News UK RSS and *The Gazette* and the check result is recorded
- **THEN** the stored check record and open hit retain structured evidence items for both sources (Google News headlines with URLs and Gazette notice citations with source attribution) alongside all `sources_searched`

#### Scenario: Sanctions hit preserves target citation
- **WHEN** a sanctions screen returns a `potential_match` against the UK Sanctions List and the check result is recorded
- **THEN** the stored check record and open hit retain the source attribution (`UK Sanctions List (FCDO/OFSI)`), target reference citation (`unique_id` / `ofsi_id` and regime), and list version

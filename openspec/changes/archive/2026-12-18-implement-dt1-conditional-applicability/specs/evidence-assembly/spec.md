## ADDED Requirements

### Requirement: Conditional information
After case registration, uncovered conditional information SHALL become required. Consent and data protection remain mandatory regardless of prior evidence.

#### Scenario: Conditional information
- **WHEN** a conditional item needs fresh evidence
- **THEN** report missing information as required while retaining consent and data protection controls.

## MODIFIED Requirements

### Requirement: Information gaps against the checklist
The system SHALL compare the captured information classes with the DT-1 checklist. It SHALL report as missing any required class not captured, and as required any uncovered conditional class after evaluation, otherwise as conditional before evaluation. Consent and data-protection classes SHALL always be required. Low-confidence items and open information requests SHALL also be listed.

#### Scenario: Consent always required
- **WHEN** a case has no consent item, whatever its case types
- **THEN** "consent" is listed as missing

### Requirement: Registry comparison
The system SHALL fetch Companies House data with provider and date, compare supplied entity details, active directors and PSC/shareholders (normalising dates of birth at `YYYY-MM` precision), and reconcile supplied ownership to 100% within policy tolerance. Confirmed links require officer/PSC ID or exact normalised name plus `YYYY-MM` DOB; misspelled, shortened, name-only, or ambiguous names SHALL be stored as unresolved discrepancies with candidate records for an Onboarding Analyst to resolve.

#### Scenario: Director missing from registry
- **WHEN** the dealer lists a director who is absent from the registry record
- **THEN** a discrepancy is stored with `resolved_by` empty and `name_resolved: false` on that party, and the gate treats it as blocking

#### Scenario: Unknown registered number
- **WHEN** the registry has no record for the number
- **THEN** the lookup returns "unavailable" and asks for a manual alternative with evidence

#### Scenario: Authentic registry provider recorded
- **WHEN** a Companies House record is retrieved from the live adapter
- **THEN** its provider is recorded from the adapter response (such as `"Companies House"`) with the retrieval date, without a hardcoded `"STUB"` suffix

#### Scenario: Linked by date of birth
- **WHEN** supplied director `P-1` "A. Director" born 1975-06-14 matches the registry officer "A. Director" born 1975-06
- **THEN** no discrepancy is stored, `P-1` records that officer's ID, and `P-1` is marked `name_resolved: true`

#### Scenario: Misspelled or shortened name paired as potential match
- **WHEN** supplied director `P-1` "Robbert Forester" (or "Robert Forrester") is compared against Companies House active director "Robert Thomas Forrester"
- **THEN** a potential-match discrepancy is stored for `P-1` carrying the candidate Companies House record ("Robert Thomas Forrester", officer ID, date of birth, nationality), and `P-1` stays `name_resolved: false` until resolved

#### Scenario: Name-only match
- **WHEN** supplied director `P-1` "A. Director" has no date of birth, and one registry officer has that name
- **THEN** a discrepancy "identity matched on name only" is stored for `P-1` with that candidate officer record, and `P-1` stays `name_resolved: false` for the Onboarding Analyst to confirm

#### Scenario: Two officers share the name
- **WHEN** the registry lists two officers named "John Smith" and supplied party `P-1` "John Smith" has no date of birth or officer ID
- **THEN** a discrepancy "ambiguous: 2 registry officers share this name" is stored for `P-1` with both candidate officer records

# Spec Delta

## MODIFIED Requirements

### Requirement: Registry comparison
The system SHALL retrieve the Companies House record with its authentic provider attribution and retrieval date, compare the supplied entity details, active directors and PSC/shareholder names with that record, and reconcile supplied ownership to 100% within the policy tolerance. A supplied person SHALL be linked to a registry officer only by officer ID, or by name plus date of birth; the registry record SHALL carry each active director's officer ID and date of birth (year and month) where Companies House publishes them. Each discrepancy SHALL be stored as unresolved, naming the party ID where there is one. Only the case owner SHALL resolve one, as a human decision.

#### Scenario: Director missing from registry
- **WHEN** the dealer lists a director who is absent from the registry record
- **THEN** a discrepancy is stored with `resolved_by` empty, and the gate treats it as blocking

#### Scenario: Unknown registered number
- **WHEN** the registry has no record for the number
- **THEN** the lookup returns "unavailable" and asks for a manual alternative with evidence

#### Scenario: Authentic registry provider recorded
- **WHEN** a Companies House record is retrieved from the live adapter
- **THEN** its provider is recorded from the adapter response (such as `"Companies House"`) with the retrieval date, without a hardcoded `"STUB"` suffix

#### Scenario: Linked by date of birth
- **WHEN** supplied director `P-1` "A. Director" born 1975-06 matches the registry officer "A. Director" born 1975-06
- **THEN** no discrepancy is stored, and `P-1` records that officer's ID

#### Scenario: Name-only match
- **WHEN** supplied director `P-1` "A. Director" has no date of birth, and one registry officer has that name
- **THEN** a discrepancy "identity matched on name only" is stored for `P-1`, for the case owner to confirm

#### Scenario: Two officers share the name
- **WHEN** the registry lists two officers named "John Smith" and supplied party `P-1` "John Smith" has no date of birth or officer ID
- **THEN** a discrepancy "ambiguous: 2 registry officers share this name" is stored for `P-1`

### Requirement: Credit reference needs consent
A credit-reference check SHALL NOT be performed unless a consent information item is on file. When consent is present, the check SHALL record the retrieved provider, retrieval date, and result (either commercial bureau data or public-registry credit indicators when configured). A missing or unconfigured result SHALL be reported as unavailable, with a manual alternative required.

#### Scenario: No consent on file
- **WHEN** a credit-reference lookup is attempted without a consent item
- **THEN** it returns "blocked" and no search is performed

#### Scenario: Consent present and credit indicators returned
- **WHEN** a consent item is on file and the credit-reference adapter returns a record
- **THEN** the result is stored on the case with its authentic provider attribution and retrieval date

## REMOVED Requirements

### Requirement: External sources are stubbed
**Reason**: Runtime local stub JSON files (`companies_house.json` and `screening.json`) are replaced by live public data adapters inside `external-adapters`, while automated tests inject isolated offline fixtures.
**Migration**: Configure `COMPANIES_HOUSE_API_KEY` (and optional sanctions/credit-reference settings) in `.env` for live lookups; unconfigured or unreachable sources return `unavailable` (`REQ-092`).

# Spec Delta

## MODIFIED Requirements

### Requirement: Registry comparison
The system SHALL compare the supplied entity details, directors and shareholdings with the Companies House record, and SHALL reconcile ownership to 100% within the policy tolerance. A supplied person SHALL be linked to a registry officer only by officer ID, or by name plus date of birth. Each discrepancy SHALL be stored as unresolved, naming the party ID where there is one. Only the case owner SHALL resolve one, as a human decision.

#### Scenario: Director missing from registry
- **WHEN** the dealer lists a director who is absent from the registry record
- **THEN** a discrepancy is stored with `resolved_by` empty, and the gate treats it as blocking

#### Scenario: Unknown registered number
- **WHEN** the registry has no record for the number
- **THEN** the lookup returns "unavailable" and asks for a manual alternative with evidence

#### Scenario: Linked by date of birth
- **WHEN** supplied director `P-1` "A. Director" born 1975-06 matches the registry officer "A. Director" born 1975-06
- **THEN** no discrepancy is stored, and `P-1` records that officer's ID

#### Scenario: Name-only match
- **WHEN** supplied director `P-1` "A. Director" has no date of birth, and one registry officer has that name
- **THEN** a discrepancy "identity matched on name only" is stored for `P-1`, for the case owner to confirm

#### Scenario: Two officers share the name
- **WHEN** the registry lists two officers named "John Smith" and supplied party `P-1` "John Smith" has no date of birth or officer ID
- **THEN** a discrepancy "ambiguous: 2 registry officers share this name" is stored for `P-1`

### Requirement: External sources are stubbed
Until real adapters exist, Companies House, the credit bureau, sanctions screening and adverse media SHALL be served from local stub data. Stubbed results SHALL be labelled as STUB. The Companies House stub SHALL give each officer and shareholder an officer ID and, for individuals, a date of birth (year and month). A screening stub entry SHALL be able to carry a date of birth, used to tell namesakes apart.

#### Scenario: Stub provider labelled
- **WHEN** a Companies House record is retrieved
- **THEN** its provider is recorded as "Companies House (STUB)"

#### Scenario: Stub officers carry identifiers
- **WHEN** the stub record for 01234567 is retrieved
- **THEN** each officer in it has an officer ID and a date of birth

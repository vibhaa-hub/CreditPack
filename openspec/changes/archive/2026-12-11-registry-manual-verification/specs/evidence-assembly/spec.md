## ADDED Requirements

### Requirement: Discrepancy resolutions survive reruns
When the registry comparison runs again, a discrepancy identical to a resolved one SHALL keep its resolution. Identical means the same party ID, field, supplied value, registry value and issue. A changed or new discrepancy SHALL start unresolved. This SHALL hold for the "company not found" discrepancy too.

#### Scenario: Unchanged discrepancy
- **WHEN** the Onboarding Analyst resolved "director A. Director not on registry" for `P-1`, and preparation runs again with the same supplied and registry data
- **THEN** the discrepancy is still resolved, by the same person with the same resolution

#### Scenario: Changed discrepancy
- **WHEN** a resolved discrepancy for `P-1` reappears with a different registry value after a rerun
- **THEN** it is unresolved and the gate blocks on it again

### Requirement: Unavailable registry asks for a manual verification
When the registry lookup is unavailable, the lookup SHALL say that the Onboarding Analyst must record a manual registry verification with evidence, and agents SHALL be able to read that verification once it is recorded.

#### Scenario: Lookup unavailable
- **WHEN** the Companies House lookup returns unavailable
- **THEN** the response names the manual registry verification as the way forward

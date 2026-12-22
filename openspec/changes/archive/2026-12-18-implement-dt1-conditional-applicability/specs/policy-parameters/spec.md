## ADDED Requirements

### Requirement: Evidence age
Cross-case reuse SHALL require an explicit validity period for each evidence class, including KYC, AML and CRA. Calendar age runs from the original evidence date through the inclusive final day. Missing, invalid and future dates are ineligible.

#### Scenario: Evidence age
- **WHEN** a validity period is unset
- **THEN** require fresh evidence. Configured age in calendar days includes the final day and excludes future dates.


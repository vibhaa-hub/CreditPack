## ADDED Requirements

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

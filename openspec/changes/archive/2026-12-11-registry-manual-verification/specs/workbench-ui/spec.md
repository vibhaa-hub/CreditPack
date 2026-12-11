## ADDED Requirements

### Requirement: Manual registry verification in the workbench
When the registry lookup was unavailable, the Evidence tab SHALL show that a manual registry verification is needed. It SHALL let the Onboarding Analyst open a dialog to record one, choosing the evidence from the case's documents. A recorded verification SHALL be shown with its source, date, outcome, details, document and recorder.

#### Scenario: Analyst records a verification
- **WHEN** the Onboarding Analyst opens a case whose registry lookup was unavailable, and records a verification citing an uploaded extract
- **THEN** the Evidence tab shows the verification, and the "registry verification outstanding" gap disappears from the Gate tab

### Requirement: Consent can be recorded in the workbench
The Information items section SHALL let the case owner record consent, choosing the evidence from the case's documents and entering the consent date.

#### Scenario: Owner records consent
- **WHEN** the case owner records consent citing the uploaded application form
- **THEN** a consent item appears in Information items with that document as its source

### Requirement: Credit report recorded from the Evidence tab
The Evidence tab SHALL let a case owner or Onboarding Analyst record an uploaded credit report, choosing it from the case's documents. A recorded report SHALL be shown with provider, report date, result, document and recorder, marked as recorded manually.

#### Scenario: Report shown
- **WHEN** a credit report is recorded
- **THEN** the credit reference section shows it as "recorded manually" with its provider and report date

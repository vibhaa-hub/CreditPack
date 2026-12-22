# workbench-ui Specification

## Purpose

Gives signed-in people a web workbench to open cases, watch agents work, see what is waiting on their role, and act at human gates. The UI shows only what the server allows and enforces no rules itself.

## Requirements

### Requirement: Sign-in gate
Anyone who is not signed in SHALL be sent to the login page, and the page they asked for SHALL be kept as the return target. After signing in, they SHALL reach the case list or their return target.

#### Scenario: Deep link while signed out
- **WHEN** a signed-out user opens /cases/wb-123/checks
- **THEN** they see the login page, and after signing in they land on that case's Checks tab

### Requirement: Case list and queue
The Cases screen SHALL list every case with its ID, dealer, owner, stage, gate status, run state and what it is waiting on. It SHALL have a text search and a stage filter. The My queue screen SHALL list the items waiting on the user's roles across all cases, each linking to the right case tab — including routing unresolved registry and name discrepancies to the Onboarding Analyst role (linking to the Evidence tab).

#### Scenario: Queue for an analyst
- **WHEN** a financial crime analyst opens My queue and a case has an open hit
- **THEN** the item "Disposition ... for party / check" links to that case's Checks tab

#### Scenario: Discrepancy routed to Onboarding Analyst queue
- **WHEN** an onboarding analyst opens My queue and a case has an unresolved Companies House discrepancy
- **THEN** the item "Resolve registry discrepancy: ..." appears in the onboarding analyst's queue and links to that case's Evidence tab

### Requirement: New case with documents
The New case screen SHALL take request text and documents by drag-and-drop or by file picker: PDF, Word, Excel, CSV, text or email, up to 20 MB each. The user SHALL be able to start preparation immediately. The server SHALL refuse a case with no request text. Where sample cases exist, the user SHALL be able to open one, which starts preparation.

#### Scenario: Oversized file
- **WHEN** a 25 MB file is added
- **THEN** it is rejected with "larger than 20 MB"

### Requirement: Case page with live progress
The case page SHALL show:
- the case header: ID, dealer, owner, case types, gate status, run state, submission and outcome
- the run buttons the user is allowed to use
- a seven-stage preparation progress stepper
- banners for a failed or interrupted run
- ten tabs: Gate, Evidence, Checks, Analysis, Narrative, Request, Submission, Credit, Handoffs and Audit

The tab SHALL be part of the URL.

#### Scenario: Run button hidden without permission
- **WHEN** a pricing authority opens a case
- **THEN** no "Run preparation" button is shown

#### Scenario: Interrupted run banner
- **WHEN** the case status is "interrupted"
- **THEN** a warning says the run was interrupted and work up to the last completed agent is saved

### Requirement: Live updates
The case page SHALL subscribe to the case's server-sent event stream. Each change event SHALL refresh the case, the audit trail, the case list and the queue. While a run is in progress, the case SHALL also refresh every 3 seconds.

#### Scenario: Another user acts
- **WHEN** another user dispositions a hit on a case this user has open
- **THEN** the page updates without a manual reload

### Requirement: Approval dialogs show evidence first
Each human-gate action SHALL open a dialog that shows the evidence the approver must see, followed by the required fields. Confirm SHALL stay disabled until the required fields are filled in. Server refusals SHALL be shown as error messages with the server's reason.

#### Scenario: Server refusal shown
- **WHEN** the server refuses an approval because the evidence changed
- **THEN** the user sees an error message with that reason, and the data refreshes

### Requirement: Theme
The UI SHALL follow the system light or dark setting by default, and the user SHALL be able to switch it from the top bar.

#### Scenario: Toggle theme
- **WHEN** the user clicks the theme button in dark mode
- **THEN** the UI switches to light mode

### Requirement: Parties shown with their IDs
Wherever the workbench shows a party (the parties table, check register, open hits, dispositions, discrepancies and exceptions), it SHALL show the party ID next to the name. The parties table SHALL also show each party's roles and identifiers (date of birth, nationality, officer ID, company number).

#### Scenario: Namesakes distinguishable
- **WHEN** a case has `P-1` and `P-2`, both named "John Smith"
- **THEN** the Checks tab shows "John Smith (P-1)" and "John Smith (P-2)" on separate register lines

### Requirement: Manual checks pick a party
The manual-check dialog SHALL let the analyst choose the party from the case's parties (shown by name and party ID) rather than type a name.

#### Scenario: Party picker
- **WHEN** an analyst opens the manual-check dialog
- **THEN** the party field lists each party as "<name> (<party ID>)", and free text is not accepted

### Requirement: Possible duplicates can be resolved in the workbench
The Evidence tab SHALL list unresolved possible duplicates, showing both parties with their identifiers and recorded checks. The case owner SHALL be able to open a dialog to confirm the parties are distinct or merge them, with a required reason.

#### Scenario: Owner resolves a duplicate
- **WHEN** the case owner opens the duplicate dialog for `P-1` and `P-2` and chooses "distinct" with a reason
- **THEN** the possible duplicate is shown as resolved, and the R1 gap disappears from the Gate tab

### Requirement: Manual verification views show attributed sources and clickable links
Whenever the workbench displays screening hits, check register evidence, registry discrepancies, public credit indicators, or other items awaiting manual verification, it SHALL show each contributing source clearly: clickable `http(s)` links alongside headlines for web or news hits (such as Google News), and explicit source labels with structured citations (plus clickable verification links when available) for official registries, notices, or non-URL evidence.

#### Scenario: News hit shows headline and clickable URL on Checks tab
- **WHEN** a party has a `potential_match` from Google News UK RSS in the check register or Hits awaiting disposition
- **THEN** the Checks tab and the disposition dialog display the source name, each article headline, and a clickable external link opening in a new tab

#### Scenario: Multi-source hit displays every contributing source
- **WHEN** a party has a `potential_match` identified from both Google News UK RSS and *The Gazette*
- **THEN** the Checks tab and the disposition dialog display the Google News headlines with clickable URLs alongside *The Gazette* source label and notice citation (with its verification link when present), plus the list of sources searched

#### Scenario: Non-URL or official source shows clear source citation
- **WHEN** a verification finding comes from an official list, registry, or captured document without a direct web URL (such as a UK Sanctions List designation or internal evidence citation)
- **THEN** the UI clearly names the source and renders the structured citation details (such as target ID, notice code, or document reference) rather than hiding provenance in unlabelled text

#### Scenario: Other manual-verification roles see authoritative sources
- **WHEN** a case owner or other authorised reviewer opens a registry discrepancy, public credit indicator, or manual-verification dialog on the Evidence or Analysis tabs
- **THEN** the view surfaces the authoritative source attribution and clickable verification links (such as the Companies House company page or Gazette notice links) when available

#### Scenario: Legacy or manual check without structured items falls back cleanly
- **WHEN** a check record only contains a plain-text `evidence_ref` with no structured `evidence_items`
- **THEN** the Checks tab and disposition dialog still render `evidence_ref` without error

### Requirement: Three-mode Onboarding Analyst discrepancy resolution dialog
For party/name discrepancies on the Evidence tab, the workbench SHALL show the Resolve action only to an Onboarding Analyst (hiding or denying it for Account Managers and Wholesale Managers) and offer three modes: one-click read-only adoption of a candidate Companies House record (default when candidates exist), manual identity entry requiring a documentary evidence reference (fallback when not on Companies House), or dismissing a non-party with a rationale.

#### Scenario: One-click adoption of Companies House candidate without manual typing
- **WHEN** an Onboarding Analyst opens the Resolve dialog for "Robbert Forester" with candidate "Robert Thomas Forrester (born 1966-02)"
- **THEN** Mode A is selected by default showing the candidate's read-only Companies House attributes, and confirming resolves the party and updates the Checks tab without manual re-typing

#### Scenario: Account Manager sees permission denial on discrepancy resolution
- **WHEN** an Account Manager views an unresolved registry discrepancy on the Evidence tab
- **THEN** no Resolve button is active and the UI explains that only an Onboarding Analyst may resolve registry discrepancies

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

### Requirement: Decision visibility
Case detail SHALL show markers, evaluated decisions, evidence dates, reasons and approved version references where available. Satisfied work SHALL cease to appear as pending.

#### Scenario: Decision visibility
- **WHEN** a user inspects a case
- **THEN** show markers, reasons, evidence dates and source references and suppress satisfied tasks.

### Requirement: Registry comparison details
When a reviewer opens case details, the system SHALL display the original source, dates, submitted names, verified candidates, differences and decision reasons.

#### Scenario: Registry comparison details
- **WHEN** a reviewer opens case details
- **THEN** display the original source, dates, submitted names, verified candidates, differences and decision reasons.

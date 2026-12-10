# Spec Delta

## ADDED Requirements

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

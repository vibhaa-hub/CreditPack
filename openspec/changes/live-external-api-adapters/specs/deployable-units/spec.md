# Spec Delta

## MODIFIED Requirements

### Requirement: External data behind one LDU
All calls to external data sources (registry, sanctions, adverse media, credit reference) SHALL go through the `external-adapters` LDU. That LDU SHALL enforce a per-provider rate limit and return authentic provider provenance on results across both single-process and distributed modes.

#### Scenario: Provider rate limit
- **WHEN** agents across several LDUs request more registry lookups per second than the configured limit
- **THEN** the excess requests wait instead of reaching the provider, and every result is still returned

#### Scenario: Active provider set reported on health check
- **WHEN** a caller queries `GET /health` on `external-adapters`
- **THEN** it reports `adverse_media`, `companies_house`, `credit_reference`, and `sanctions` as its active providers

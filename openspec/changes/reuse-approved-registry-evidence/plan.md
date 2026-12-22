# Registry evidence reuse
1. Resolve registration from a supplied number or a unique approved legal name and registered address. Missing or conflicting identification requires clarification.
2. Before external retrieval select the latest eligible submitted pack and recheck approval, handoffs, conditions and identity. Preserve its original evidence date.
3. Compare current dealer-supplied names and roles with verified history. Separate inherited fields from the current submission. Verify affected officer and PSC lists, retaining unrelated eligible checks. Refer omissions and unverified beneficial ownership for review.
4. Share only corporate indicators with the consent-controlled credit proxy. Recheck source, identity, risk and age at submission.
5. Show reasons and source dates in case detail. Apply seven calendar days inclusively to both demo windows. Configure the companion registry-policy.yaml or override in policy.yaml after all workers upgrade. Unset rules in other policies require fresh data.
6. Verify seven case types, missing number, names only, affected parties and UBOs, ambiguity and risk, expiry and revocation. Validate archived and active requirements, Python suites, generated architecture map, frontend bundle and disposable Docker image.

## Manual verification

Rebuild all application services together to enable the new graph and tool arguments. Keep the database and object storage volumes. The local demo loads entity_verification and party_verification from cpa_agents/registry-policy.yaml under the 0.3-dt1-demo profile. Explicit keys under validity_days in the main policy take precedence, including null. Deploy those main-file keys only once all workers support them. The registry_result limit remains independent.

Use an approved submitted case with verified directors, shareholders, dated Companies House data and handoffs. Satisfy any conditions with evidence. Start an increased borrowing case for the same company, submitting the same names and roles without birth dates. On the overview, expand Submitted and approved parties to inspect inherited fields. The original retrieval date must remain unchanged. A different name or ownership percentage should refresh the relevant officer or control list. An omission requires verification. Without a company number, provide a matching registered address with the legal name. A name alone leaves the registration unresolved.

The public credit proxy still requests Gazette notices with consent. Companies House lists people with significant control, which may omit indirect beneficial owners. Review unresolved ownership with supporting documents. No test data is pre-approved in the running application.

## Verification results
The final isolated Docker build passed 557 tests with 12 skips. A separate Postgres run passed the existing distributed sample parity test. The 12 registry scenarios and 12 DT-1 scenarios passed with offline providers, including workbench runs for samples 04 to 06. TypeScript, the frontend production build, the architecture map, Docker Compose validation, and OpenSpec strict validation passed. All 16 existing services remained healthy at the health check. No live Companies House requests or deployment were performed.

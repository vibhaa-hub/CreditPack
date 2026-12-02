ILLUSTRATIVE DEMO CASE FOR LIVE EXTERNAL VERIFICATION (Vertu Motors plc - 05984855).
What this case shows in the workbench:
- Live UK Sanctions List (FCDO/OFSI) screening runs immediately with no API key, indexing GOV.UK XML into shared uk_sanctions.sqlite3.
- Live Public Adverse Media screening checks Google News UK RSS (and Companies House Disqualified Officers when COMPANIES_HOUSE_API_KEY is set).
- When COMPANIES_HOUSE_API_KEY is set in .env: live Companies House profile, officers, PSCs, charges, and public-registry credit indicators are retrieved for 05984855.
- When COMPANIES_HOUSE_API_KEY is blank: Companies House and credit-reference checks safely report 'unavailable' (prompting REQ-092 manual evidence) without failing the run.

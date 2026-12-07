# Design

## Context

See proposal.md (Why). Today `state["parties"]` is a list of `{name, role, pct, individual, source}`. Every consumer keys on `name.lower()`:
- `rules/checks.py`: `parties_from_state`, `latest`, `register_status`
- `tools/entity.py`: `record_party` replaces on name and role
- `rules/registry.py`: `compare_people`
- `tools/diligence.py`: `record_check_result`, the hits it opens, `request_hit_disposition`
- `rules/gate.py`: exception items `"<party>/<check>"`
- `workbench/gates.py`: disposition evidence, manual checks
- `run.py`: simulated humans

The screening adapters (`ldu/services/adapters.py`) take a single `party` string.

Constraints that shape the approach:
- Rules stay deterministic, in `rules/` (no thresholds or matching logic in prompts or tool bodies).
- The three due-diligence sub-agents run in parallel. They write `checks` and `hits_open` to `<key>@<agent>` partitions, merged after the join. Parties are written only by `entity_structure`, which runs alone on its branch, so party writes have no parallel writers.
- Agents call tools by name and arguments chosen by a model, so the tools must refuse bad party references rather than trust them.

## Goals / Non-Goals

**Goals:**
- One function decides "same party or not", and every layer uses its output (the party ID) instead of re-matching names.
- An agent cannot attach a result to a party that does not exist, and cannot attach it by name.
- No silent merges: anything resting on a name alone goes to a person.

**Non-Goals:**
- Fuzzy name matching (initials, nicknames, transliteration). Names are compared after normalisation only; variants surface as discrepancies or possible duplicates for a person to resolve.
- Letting document ingestion record parties (separate follow-up).
- Migrating stored sessions.
- Real KYC, ID&V or screening providers.

## Decisions

### D1. Party ID is assigned by the system, sequential per case; the entity is synthesised as `P-0`
`record_party` assigns `P-<n>` from a per-case counter `party_seq` kept in state, so IDs are never reused after a merge. The entity is not stored in `parties`. A helper `party_list(state)` in `rules/parties.py` returns `P-0` (built from `dealer_name` and `registered_number`, with `company_number = registered_number`) followed by the stored parties. Every consumer reads parties only through this helper.

*Alternatives:* a UUID (unreadable in the UI and in agent prompts, and models copy it badly); a hash of name and date of birth (changes when an identifier is added, and collides for namesakes without a date of birth); storing `P-0` at `register_case` (duplicates the case header, which can drift).

### D2. Identity resolution lives in one pure function
`rules/parties.py: resolve(parties, candidate) -> (action, party_id, conflict)`. It works through these cases in order:
1. An explicit `party_id` means update that party, but a conflicting identifier is refused.
2. An equal officer ID or company number means the same party. (Recording a party cannot supply an officer ID (D10), so in practice this is the company number; officer IDs matter for merges and for later registry comparisons.)
3. An equal normalised name plus equal date of birth means the same party.
4. An equal normalised name where a date of birth exists on both sides and differs means a new party, with no flag.
5. An equal normalised name otherwise means a new party plus a possible duplicate.
6. Anything else means a new party.

Name normalisation reuses `registry.norm_name`. The function and `merge(state, keep, drop)` are unit-tested without ADK.

*Alternative:* matching inside each tool (what exists today, and the source of the drift).

### D3. Parties carry `roles: [...]`, not one `role`
A person who is both director and shareholder is one party with two roles. That gives one set of register lines and one KYC. `pct` stays on the party (shareholding). The register builder and the registry comparison filter on `"director" in roles`.

### D4. Tools take `party_id`; display names are derived, never accepted as keys
`record_check_result`, `sanctions_screen`, `adverse_media_search`, `request_hit_disposition` and `record_verification` take `party_id: str`. Unknown IDs return `{"status": "error", "message": "unknown party", "parties": [{"party_id", "name", "roles"}]}`, so the model can correct itself in one step. Check records and hits store `party_id` plus `party_name` (a display copy taken from the party at write time). `latest()` and `register_status()` match on `party_id` only. `check_register` output lists `party_id` first, so agents copy IDs from it.

*Alternative:* accept either an ID or a name and resolve names. This was rejected because it reintroduces name keys, and namesakes would be ambiguous anyway.

### D5. Screening adapters receive an identity dict
`adapters.lookup("sanctions", party={"name", "dob", "nationality", "individual"})`. The stub's screening entries become either a string (as today) or `{"result", "dob"}`. A listed `dob` that differs from a known party `dob` gives `clear` with `matched_on: ["name", "dob: differs"]`. A missing party `dob` gives the listed result (so a person must decide). The LDU HTTP endpoint for adapters passes the dict through unchanged.

### D6. Registry linking writes the officer ID onto the party
`compare_with_registry` links each supplied person to registry officers:
- **Officer ID equal**, or **name and date of birth equal:** linked. The tool sets `ch_officer_id` on the party, so later steps and screening can use it.
- **Name equal and exactly one officer, but no date of birth to compare:** a discrepancy "identity matched on name only", with the party ID.
- **Two or more officers share the name:** a discrepancy "ambiguous: N registry officers share this name".

The existing "supplied but not on registry" and "on registry but not supplied" discrepancies stay. They now carry the party ID or officer ID. A name-only link is never written onto the party; only the case owner's resolution confirms it.

### D7. Possible duplicates are state plus an R1 gate rule; resolution is a workbench human action
`state["possible_duplicates"] = [{id, party_ids: [a, b], name, resolved_by, outcome, reason}]`. The gate adds an R1 gap per unresolved entry. The new action `resolve_duplicate_party` (case owners, in `permissions.CASE_OWNERS` and `PACK_EDITS`) records either `distinct` or `merge`. A merge calls `rules/parties.merge`, which keeps the lower ID, unions roles, fills empty identifiers (refusing on conflict), rewrites `party_id` in `checks`, `hits_open`, `hit_dispositions`, `exceptions` items, `verifications` and `registry_discrepancies`, and removes the dropped party. Like every action, it is audited first and applied second.

### D8. Exceptions name `<party_id>/<check>`
`gate._exception_for` already compares item strings. Register lines expose `item = f"{party_id}/{check}"`, so the gate and the workbench produce the same key.

### D9. Skills are updated to match the tools
The entity-structure skill records date of birth, nationality and officer ID when supplied, and passes `party_id` when adding a role to an existing person. The due-diligence skill works from the register's `party_id`s and is told never to invent a party.

### D10. `record_party` takes dealer-supplied data only; officer IDs come from a confirmed registry link
The case 2 live run showed `entity_structure` copying the officer ID and date of birth from the Companies House record onto the party it recorded, with the registry as its source. The registry comparison then "confirmed" the party against the data it was copied from, which is circular. So `record_party` has no `ch_officer_id` parameter: only `compare_with_registry` writes it, after linking on name plus a dealer-supplied date of birth. The entity-structure skill says party details come from what the dealer supplied (request, application form) and never from the registry record, and that the dealer is always `P-0` (the tool's refusal says so too). Copying a date of birth from the registry can't be blocked by a parameter, so it stays a skill rule. The audit trail shows each record_party call's source, so a person can check it.

*Alternative:* refuse a `source` that names the registry. Rejected as a brittle text heuristic that a model could word around.

## Risks / Trade-offs

- [A model copies a date of birth from the registry onto a party (D10)] → A skill rule, plus the source in the audit trail; not enforceable by parameters.
- [Models pass a name where an ID is expected] → The refusal lists valid IDs and names. Covered by a tool test. The skills show IDs in examples.
- [More R1 blocks on cases without dates of birth (registry name-only links)] → This is intended (no silent identity). The sample 01 request text gains a date of birth so the clean demo case still reaches PASS. run.py's simulated owner resolves name-only discrepancies.
- [The merge rewrites history-bearing lists] → The audit trail keeps the pre-merge state, because the event is appended before it is applied. The merge refuses conflicting identifiers.
- [Partitions during the DD fan-out] → Parties are not written in the fan-out. Check and hit records gain fields but keep their partition keys, so the merge logic is unchanged.
- [Breaking change to stored sessions] → It's prototype data. Release notes say to re-run open cases. Old records without `party_id` simply match no register line (they show as outstanding), so they never wrongly count.

## Migration Plan

No data migration. Deploy code and stubs together. Cases opened before the change must be re-opened and re-run. Roll back by reverting the commit. Old sessions written by the new code would carry extra fields that the old code ignores.

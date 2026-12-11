## Why

The credit reference fix closed one case of two recurring faults. In the first, an external lookup fails and no person can record a manual alternative. In the second, an agent rerun overwrites a human decision. Two more cases of the same faults remain:

- **Companies House unavailable.** When the lookup is unavailable (no key, timeout, outage), the gate raises no gap. The dealer's directors and shareholders are never compared with the register, and no one can record a manual registry check.
- **Discrepancy resolutions lost.** Rerunning preparation wipes every registry discrepancy resolution the Onboarding Analyst recorded.

A third, smaller gap: consent to searches can only be captured by the document agent. If the agent misses the consent wording, the credit search stays blocked.

## What Changes

- **Gate.** When the registry record is `unavailable` and no manual registry verification is on file, the gate blocks with R1 "registry verification outstanding".
  - A manual verification with outcome "differences found" keeps an R1 block until the differences are resolved or an authorised exception is recorded.
  - Registry validity (R6) counts from the manual verification's date when the live record is unavailable.
- **New human action `record_registry_verification`** (Onboarding Analyst; a pack edit). The analyst records:
  - the evidence document: one of the case's documents, such as a Companies House extract;
  - source, date checked, outcome and details of what was checked.

  It is stored in a new state key, `registry_verification`, never in `registry_record`. That key is rewritten by every lookup, so storing the verification there would repeat the credit reference overwrite bug.
- **Discrepancy resolutions carry over.** When preparation reruns, a registry discrepancy identical on party ID, field, supplied value, registry value and issue keeps its resolution. Changed or new discrepancies start unresolved. The "company not found" path behaves the same way.
- **New human action `record_consent`** (Account Manager, Wholesale Manager; a pack edit). It adds a consent information item linked to an uploaded document, so the credit search can run when the agent missed consent.
- **Specs brought up to date.** The external-data-verification spec now describes the credit reference behaviour already in the working tree:
  - `manual` mode, with `unavailable` kept as an alias;
  - an unknown mode is treated as `manual`;
  - the Record credit report action;
  - the credit outcome reference stored as `credit_decision_reference`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `pack-completeness-gate`: R1 adds "registry verification outstanding" and "registry differences recorded". R6 registry validity counts from a manual verification's date.
- `human-decisions`: two new actions with their roles and required fields: `record_registry_verification` and `record_consent`.
- `evidence-assembly`:
  - registry comparison keeps resolutions of unchanged discrepancies across reruns;
  - an unavailable registry asks for a manual verification by the Onboarding Analyst;
  - consent can be recorded by a person.
- `external-data-verification`: credit reference modes (`public_proxy`, `manual`), the manual credit report, and the credit decision reference.
- `workbench-ui`:
  - the Evidence tab offers Record registry verification when the registry is unavailable;
  - the Information items section offers Record consent.

## Impact

- **Code:**
  - `cpa_agents/rules/gate.py`
  - `cpa_agents/tools/entity.py` (`compare_with_registry`, `companies_house_lookup` not-found path)
  - `workbench/gates.py` (two handlers, plus a case-document helper shared with `_record_credit_report`)
  - `workbench/permissions.py`
  - `workbench/frontend/src/components/tabs.tsx`
  - `cpa_agents/mesh/agents.py` (narrative and identity agents read `registry_verification`)
  - the skills `cpa-entity-structure` and `cpa-due-diligence-screening`
- **State:** new key `registry_verification`, written only by a human action and read by the gate and agents. `compare_with_registry` now reads `registry_discrepancies`.
- **No new endpoint, agent, LDU or workflow node.** Both actions use `/api/cases/{sid}/act/{action}`.
- **Generated and docs:**
  - `cpa_agents/ldu/architecture_map.json` (regenerate)
  - README
  - architecture doc (Claude Doc): section 7 gate table, roles table, and the agent and tool reference tab
- **Builds on the uncommitted credit report change** in the working tree.



- **12 capabilities** in the AST: CAP-01 to CAP-12
- **19 unique agents**
- **16 LDU entries:** 14 active and 2 planned
  - **9 active agent LDUs** host the 19 agents.
  - **5 active supporting LDUs** provide UI, API, orchestration, extraction, and adapters.
  - **2 planned LDUs** are not active yet.

## Capability-to-LDU-to-agent map

| Capability | LDU(s) | Agent(s) |
|---|---|---|
| **CAP-01 Intake & triage** | `intake`; `workbench-api` | `intake_classifier_agent` |
| **CAP-02 Information gathering** | `evidence`; `document-extraction`; `workbench-api` | `document_ingestion_agent`, `gap_consolidator_agent` |
| **CAP-03 Entity & ownership verification** | `entity`; `external-adapters`; `workbench-api` | `entity_structure_agent` |
| **CAP-04 Due diligence** | `due-diligence`; `external-adapters`; `workbench-api` | `dd_sanctions_agent`, `dd_identity_agent`, `dd_adverse_media_agent`, `dd_summary_agent` |
| **CAP-05 Financial analysis** | `financial` | `financial_analysis_agent` |
| **CAP-06 Credit application authoring** | `narrative`; `workbench-api` | `nd_business_background_agent`, `nd_management_assessment_agent`, `nd_conduct_performance_agent`, `nd_security_esg_agent`, `nd_critic_agent` |
| **CAP-07 Lending request & pricing** | `pack`; `workbench-api` | `pack_request_agent` |
| **CAP-08 Credit submission** | `pack`; `workbench-api` | `pack_validation_agent`, `pack_transmit_agent` |
| **CAP-09 Post-approval fulfillment** | `post-approval`; `workbench-api` | `post_approval_agent` |
| **CAP-10 Periodic review** | `post-approval`; `review-scheduler` *(planned)* | `post_approval_agent`; no scheduler agent yet |
| **CAP-11 Master-data reuse** | `master-data`; `external-adapters` | `bureau_external_agent` |
| **CAP-12 Governance, audit & telemetry** | `telemetry` *(planned)*; audit is also implemented in shared code | No agent assigned |

The per-capability agent counts add to 20 because `post_approval_agent` supports both CAP-09 and CAP-10. The **unique total is 19**. Agent definitions are in `agents.py`.

## Supporting LDU inventory

| Supporting LDU | Status | What it does |
|---|---|---|
| `workbench-ui` | Active | Serves the browser interface |
| `workbench-api` | Active | API, role permissions, and human gate actions |
| `case-orchestrator` | Active | Runs the workflow graph and dispatches agent steps |
| `document-extraction` | Active | Extracts text, tables, and structured facts from documents |
| `external-adapters` | Active | Connects to external data providers |
| `review-scheduler` | Planned | Future review scheduling |
| `telemetry` | Planned | Future telemetry unit |


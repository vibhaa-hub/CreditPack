# Credit Pack Assessment: Low-Level Design

**Scope.** This document describes how the code in `cpa_app/` works: every folder and file, the
functions that matter, the order things happen in, and the rules that decide what passes, blocks or
escalates. It complements `Arch.md`, which is the high-level design (business case, target agentic
architecture). Read `Arch.md` for *why*; read this for *how*.

**How to read it.** Each section starts with a short **"In plain words"** paragraph for readers who do
not write code, followed by the technical detail. File references are relative to `cpa_app/`, for
example `cpa_agents/tools/diligence.py` → `record_check_result()`. Diagrams use Mermaid (they render
on GitHub and in VS Code with a Mermaid preview extension).

**Status of the code described.** Single commit, `main` branch. External systems (Companies House,
Experian/Equifax, sanctions and adverse-media screening, the Credit system) are **stubs** backed by
JSON files. Most governed policy values in `cpa_agents/policy.yaml` are **not configured yet**. See
section 13.

---

## Contents

1. [The system on one page](#1-the-system-on-one-page)
2. [Repository map](#2-repository-map)
3. [Architecture diagrams](#3-architecture-diagrams)
4. [End-to-end flow of a case](#4-end-to-end-flow-of-a-case)
5. [Workbench (web app and human gates)](#5-workbench-web-app-and-human-gates)
6. [Agent mesh (`cpa_agents/mesh`)](#6-agent-mesh-cpa_agentsmesh)
7. [Skills (`cpa_agents/skills`)](#7-skills-cpa_agentsskills)
8. [Tools (`cpa_agents/tools`)](#8-tools-cpa_agentstools)
9. [Rules and policy (`cpa_agents/rules`, `policy.yaml`)](#9-rules-and-policy)
10. [Document extraction and file storage (`extract/`, `files.py`)](#10-document-extraction-and-file-storage)
11. [Least Deployable Units runtime (`cpa_agents/ldu`)](#11-least-deployable-units-runtime-cpa_agentsldu)
12. [Case store and audit trail (`cpa_agents/store`)](#12-case-store-and-audit-trail-cpa_agentsstore)
13. [Configuration gaps, stubs and known issues](#13-configuration-gaps-stubs-and-known-issues)
14. [Worked example: Acme Motors](#14-worked-example-acme-motors)
15. [Deployment and operations](#15-deployment-and-operations)
16. [Tests](#16-tests)
17. [Glossary](#17-glossary)

---

## 1. The system on one page

**In plain words.** A lender that funds UK car dealers must build a *credit pack* every time a dealer
asks for something: a new relationship, a bigger limit, buying another dealership. The pack holds who
the dealer is and who owns it, compliance checks (sanctions, money laundering, identity), financial
analysis and written commentary. The Credit department reads the pack and decides. Building it by hand
takes 90+ minutes and a lot of chasing.

This application has a team of AI agents do the preparation and a web workbench where people make
every decision. The agents read the dealer's documents, look up registries, run checks, calculate
ratios and draft commentary. They **cannot** approve credit, clear a sanctions hit, set pricing or
submit the pack. Those steps belong to named people, and the code makes it physically impossible for
an agent to do them.

Three principles run through every file:

| Principle | How the code enforces it |
|---|---|
| Agents prepare, people decide | No tool records an approval; "gate" tools only add an item to `pending_human`. Decisions go through `workbench/gates.py`, checked by `workbench/permissions.py`. |
| Everything is evidenced | Tools refuse items without a `source` or `evidence_ref`. Figures are copied by code from table cells or iXBRL tags, never retyped by the model. |
| Policy values are never invented | `rules/policy.py` returns `NOT_CONFIGURED` for unset values; every caller reports a gap instead of guessing. |

---

## 2. Repository map

```
cpa_app/
├── cpa_agents/              the agent system (Python package)
│   ├── agent.py             entry point for `adk web` / `adk run` / run.py
│   ├── mesh/                which agents exist and the order they run in
│   ├── skills/              plain-English job description per agent (SKILL.md)
│   ├── tools/               functions the agents may call
│   ├── rules/               deterministic business rules: DT tables, CALCs, gate, reconciliation
│   ├── extract/             turn PDFs/Excel/Word/iXBRL/images into pages + tables + facts
│   ├── files.py             where uploaded files live (local disk or S3)
│   ├── ldu/                 deployment units: queue, workers, orchestrator, HTTP services
│   ├── store/               database: cases, audit trail, versions, runs, jobs
│   ├── stubs/               fake external data (Companies House, screening, bureau)
│   └── policy.yaml          governed policy parameters (mostly unset)
├── workbench/               web app: FastAPI backend + React frontend
├── samples/                 fictional demo cases (01 Acme, 02 Brightway)
├── tests/                   pytest suite
├── run.py                   end-to-end demo with simulated humans (no UI)
├── start.ps1                one-command local start on Windows
├── Dockerfile               one image for every unit
├── docker-compose.yml       distributed stack: one container per unit + Postgres + S3
└── requirements.txt
```

The repository root (one level up) also holds `Arch.md` (HLD), `AST.md` (process tree with decision
tables), `Credit_Pack_Assessment_BA_Pack_v1.0.md` (requirements, REQ/BR/DT/CALC/OQ codes) and
`openspec/` (specs per capability and archived change proposals).

### Requirement codes used in the code

| Prefix | Meaning | Example |
|---|---|---|
| REQ-nnn | Functional requirement (BA pack) | REQ-033 every check has evidence |
| BR-xnn | Business rule | BR-E02 the preparer cannot authorise their own pricing |
| DT-n | Decision table | DT-3 check outcome → action |
| CALC-nnn | Defined calculation | CALC-001 gearing |
| OQ-nn | Open question the business still has to answer | OQ-06 validity periods |
| ARCH-Gnn / ARCH-Hnn | Architecture guardrail | ARCH-G07 document text is data, not instructions |
| P-nn | Process unit | P-04 due diligence |

---

## 3. Architecture diagrams

### 3.1 Logical architecture (layers)

```mermaid
flowchart TB
    subgraph People["People (browser)"]
        AM[Account / Wholesale Manager]
        FCA[Financial Crime Analyst]
        PA[Pricing Authority]
        CU[Credit Underwriter]
        OPS[Operations]
    end

    subgraph WB["workbench/ (FastAPI + React)"]
        UI[React SPA<br/>frontend/src]
        API[app.py<br/>JSON API + SSE]
        PERM[permissions.py<br/>role → action]
        GATES[gates.py<br/>human decisions]
        RUNNER[runner.py<br/>start runs]
    end

    subgraph ORCH["Orchestration (cpa_agents/ldu + mesh)"]
        RUNS[ldu/runs.py<br/>RunStore + RunExecutor]
        WF[mesh/orchestrator.py<br/>3 ADK Workflows]
        DISP[ldu/dispatch.py<br/>Dispatcher]
        Q[(step queue<br/>queue.py / pgqueue.py)]
    end

    subgraph AGENTS["Agent LDUs (ldu/worker.py)"]
        W1[intake]
        W2[entity]
        W3[evidence]
        W4[due-diligence]
        W5[financial]
        W6[narrative]
        W7[pack ...]
    end

    subgraph CORE["Agent internals"]
        SK[skills/*.md<br/>prompts]
        TL[tools/*.py]
        RL[rules/*.py + policy.yaml]
    end

    subgraph SVC["API LDUs (ldu/services)"]
        EXT[document-extraction<br/>extraction.py → extract/]
        ADP[external-adapters<br/>adapters.py → stubs/]
    end

    subgraph DATA["Data"]
        DB[(Postgres / SQLite<br/>store/schema.py)]
        FS[(files: disk / S3<br/>files.py)]
        LLM[[LLM: Gemini / Mistral<br/>via ADK / LiteLLM]]
    end

    People --> UI --> API
    API --> PERM --> GATES --> DB
    API --> RUNNER --> RUNS --> WF --> DISP --> Q
    Q --> AGENTS
    AGENTS --> SK & TL
    TL --> RL
    TL --> EXT & ADP
    AGENTS --> LLM
    EXT --> FS
    TL --> DB
    RUNS --> DB
```

### 3.2 Deployment topology (distributed mode, `docker-compose.yml`)

```mermaid
flowchart LR
    B[Browser] --> UIc[workbench-ui<br/>static bundle]
    B --> APIc[workbench-api<br/>:8080]
    APIc -- queue run --> PG[(postgres:16)]
    ORc[case-orchestrator] -- claim run / enqueue step --> PG
    subgraph agentLDUs[agent LDUs, scalable]
      A1[intake]
      A2[entity]
      A3[evidence]
      A4[master-data]
      A5[due-diligence]
      A6[financial]
      A7[narrative]
      A8[pack]
      A9[post-approval]
    end
    agentLDUs -- claim step SKIP LOCKED --> PG
    agentLDUs -- HTTP /structure --> DX[document-extraction]
    agentLDUs -- HTTP /lookup --> XA[external-adapters]
    DX --> OS[(objectstore<br/>SeaweedFS S3)]
    APIc -- upload --> OS
    INIT[init<br/>one-off schema + bucket] --> PG & OS
```

All containers run the same image; the command `run <ldu-name>` decides what each one is
(`ldu/serve.py`). In single-process mode (`CPA_LDU_MODE=inprocess`, the default for `start.ps1`) all
of this runs inside the workbench process with an in-memory queue.

### 3.3 Runtime modes

| | `inprocess` (default) | `distributed` |
|---|---|---|
| Set by | `CPA_LDU_MODE` unset or `inprocess` | `CPA_LDU_MODE=distributed` |
| Processes | One: `python -m workbench` | One container per LDU |
| Step queue | `InMemoryQueue` (`ldu/queue.py`) | `PostgresQueue` (`ldu/pgqueue.py`) |
| Who runs the workflow | `RunExecutor` inside the workbench | `case-orchestrator` replicas claim queued runs |
| Extraction / adapters | Called as Python functions | Called over HTTP (`CPA_EXTRACTION_URL`, `CPA_ADAPTERS_URL`) |
| Files | Local disk | S3-compatible store |
| Database | SQLite or Postgres | Postgres (required) |

The agent code path is identical in both modes: every agent step goes through the `Dispatcher` and a
`StepWorker`. Only the transport changes.

---

## 4. End-to-end flow of a case

**In plain words.** A case moves through three automatic runs separated by human sign-offs. The first
run prepares everything and stops. People review and approve. The second run checks the pack one last
time and sends it to Credit. Credit decides. The third run starts the follow-up tasks after approval.

### 4.1 Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Preparing: owner opens case<br/>run_preparation
    Preparing --> AwaitingPeople: await_humans<br/>(gate BLOCK or ADVISORY)
    AwaitingPeople --> AwaitingPeople: CRA, manual checks,<br/>hit dispositions, section reviews,<br/>pricing authorisation
    AwaitingPeople --> Submitting: owner authorises<br/>+ run_submission
    Submitting --> AwaitingPeople: submission_gate → blocked
    Submitting --> WithCredit: pack_transmit_agent<br/>(immutable version + sha256)
    WithCredit --> WithCredit: Credit queries
    WithCredit --> PostApproval: Credit records approval<br/>+ run_post_approval
    WithCredit --> [*]: declined
    PostApproval --> Closed: every handoff complete,<br/>every condition evidenced
    Closed --> [*]
```

### 4.2 Sequence of one preparation run (single-process mode)

```mermaid
sequenceDiagram
    autonumber
    actor Owner as Account Manager
    participant UI as React UI
    participant API as workbench/app.py
    participant Runs as workbench/runner.py<br/>+ ldu/runs.py
    participant WF as ADK Workflow<br/>mesh/orchestrator.py
    participant D as ldu/dispatch.py
    participant Q as step queue
    participant W as ldu/worker.py
    participant Ag as ADK Agent<br/>(skill prompt + tools)
    participant T as tools/*.py → rules/*.py
    participant S as store (DB)

    Owner->>UI: Open sample / New case
    UI->>API: POST /api/cases or /api/samples/{name}/open
    API->>S: save uploads (documents table, file store)
    API->>Runs: start(sid, "preparation", request text)
    Runs->>S: runs row (one live run per case)
    Runs->>WF: RunExecutor.execute → Runner.run_async
    WF->>WF: capture_request (function node)
    loop every agent node in graph order
        WF->>D: step node(agent)
        D->>Q: enqueue {state, input} on agent's LDU
        W->>Q: claim job (its LDU only)
        W->>Ag: run_step in isolated session seeded with case state
        Ag->>T: tool calls (whitelisted)
        T->>S: audit tool_called / tool_result (callbacks)
        Ag-->>W: final text
        W->>Q: complete {delta, output}
        Q-->>D: job done
        D->>WF: apply delta to case session, return output
    end
    WF->>WF: merge nodes, pack_validation_agent, await_humans
    Runs->>S: run_finished
    API-->>UI: SSE "change" events throughout
    UI-->>Owner: Gate tab lists blocks and who must act
```

### 4.3 What decides the flow at each point

| Mechanism | Where | What it decides |
|---|---|---|
| A person clicks | `workbench/app.py` `run()` | Which of the three runs starts, and when |
| Graph edges | `mesh/orchestrator.py` `build_workflows()` | Order, parallel branches, joins, merges, routes |
| Skill prompt | `skills/*/SKILL.md` | Which tools the agent chooses to call inside its step |
| Tool whitelist | `tools/__init__.py` `BY_SPECIALIST` | Which tools an agent *can* call |
| Tool validation | `tools/*.py` | Whether an action is accepted or refused |
| Rules | `rules/*.py` + `policy.yaml` | Calculations, decision tables, gate result |
| Gate DT-2 | `rules/gate.py` `evaluate()` | Whether the pack may be submitted (R1–R8) |
| Permissions | `workbench/permissions.py` `can()` | Which person may take which decision |
| Prerequisite fingerprint | `workbench/gates.py` `prereq_hash()` | That an approver saw current data (ARCH-H09) |

---

## 5. Workbench (web app and human gates)

**In plain words.** The workbench is the website people use. It shows each case in tabs (Gate,
Evidence, Checks, Analysis, Narrative, Request, Submission, Credit, Handoffs, Audit), lets people start
agent runs, and records their decisions. Every rule is checked on the server, never in the browser.

### 5.1 `workbench/app.py`: JSON API

`create_app(workflows=None, sessions=None, secret=None, ldus=None)` builds the FastAPI app:

1. Creates a `TimestampSigner` for the sign-in cookie (`cpa_wb`, 8 hours). The secret comes from
   `CPA_WORKBENCH_SECRET`; if unset a random one is used and sign-ins end on restart.
2. Chooses the runtime: distributed (only queue runs), or builds `InProcessLdus()` (the real agent
   mesh in this process).
3. Creates `Runs` (`runner.py`) and `Gates` (`gates.py`) and the ADK session service.

| Endpoint | Function | What it does |
|---|---|---|
| `POST /api/login`, `/api/logout`, `GET /api/me` | `login`, `logout`, `me` | Cookie sign-in via `users.authenticate()` |
| `GET /api/cases` | `cases` | List of cases with stage, gate, run state, waiting items |
| `GET /api/queue` | `queue` | Exception queue: items waiting on the signed-in user's roles (`waiting_on()`) |
| `POST /api/cases` | `create_case` | New case from pasted request text + uploaded files, then starts preparation |
| `GET /api/samples`, `POST /api/samples/{name}/open` | `samples`, `open_sample` | Offer and open the fictional cases in `samples/` |
| `POST /api/cases/{sid}/upload` | `upload` | Add a document (allowed types, max 20 MB) via `save_upload()` |
| `POST /api/cases/{sid}/run/{workflow}` | `run` | Start `preparation`, `submission` or `post_approval` (permission per workflow) |
| `GET /api/cases/{sid}/status` | `status` | Run state, current step, which LDU it waits on |
| `GET /api/cases/{sid}/stream` | `stream` | Server-sent events: pushes `change` when the run or audit trail changes. Wakes on Postgres `LISTEN cpa_cases`, otherwise polls. |
| `GET /api/cases/{sid}` | `case` | Full case view: state, **live gate evaluation**, permissions, prerequisite fingerprints |
| `GET /api/cases/{sid}/audit` | `audit` | The audit trail with hash-chain check |
| `POST /api/cases/{sid}/act/{action}` | `act` | Any human decision (see 5.3). Refused while a run is in progress (409). |
| `GET /{path}` | `spa` | Serves the built React app |

`waiting_on(st)` builds the exception queue: open hits → Financial Crime Analyst; CRA missing →
Onboarding Analyst; unresolved discrepancies, unexplained BLOCK differences, unreviewed sections →
Account Manager; pricing → Pricing Authority; submission → owner; outcome → Credit Underwriter;
open handoffs → Operations.

### 5.2 `workbench/permissions.py`: who may do what

Roles (`ROLES`): `account_manager`, `wholesale_manager` (both are *case owners*),
`financial_crime_analyst`, `onboarding_analyst`, `pricing_authority`, `credit_manager`,
`credit_underwriter`, `operations`, `auditor`.

| Action | Allowed roles | Extra rule in `can()` |
|---|---|---|
| create_case, upload_document, run_preparation, add_note | Case owners | |
| resolve_discrepancy, explain_difference, review_section | Case owners | |
| authorise_submission | Case owners | **Only the case's own owner** (BR-E01) |
| run_submission, resolve_query | Case owners | |
| disposition_hit | Financial Crime Analyst | |
| record_cra, record_manual_check | Onboarding Analyst, Financial Crime Analyst | |
| authorise_pricing | Pricing Authority | **Not the preparer** of the lending request (BR-E02) |
| authorise_exception | Pricing Authority, Financial Crime Analyst, Credit Manager | |
| raise_query, record_outcome | Credit Underwriter | |
| run_post_approval | Case owners, Operations | |
| update_handoff | Operations | |
| view_case, view_audit | Everyone | |

**Credit independence (REQ-088):** a user holding `credit_underwriter` is refused every action in
`PACK_EDITS`, even if they also hold another role. A refusal is audited as `access_denied` with the
reason and the corrective action.

### 5.3 `workbench/gates.py`: human decisions

`Gates.act(sid, user, action, form)` runs every decision in this order:

1. `state(sid)`: load the case as `merged_view` (parallel partitions folded in).
2. `can()`: permission check; refusal → `_denied()` writes `access_denied`.
3. **Prerequisite check (ARCH-H09)** for disposition_hit, resolve_discrepancy, review_section,
   explain_difference, authorise_pricing, authorise_submission: `prerequisites(action, st)` computes
   the data the approver must have seen; `prereq_hash()` fingerprints it. The browser sends back the
   fingerprint it was shown (`_prereq`). If they differ, the data changed since the page was opened:
   the decision is refused and audited as `process_failure`.
4. The handler `_<action>()` validates the form and calls `_decide()` →
   `store/runtime.record_human_decision()`, which **writes the audit event first, then applies the
   state change**.

| Handler | Requires | State written |
|---|---|---|
| `_disposition_hit` | Rationale | Removes the hit from `hits_open`, appends to `hit_dispositions`. "true match" keeps it open and sets `case_halted`. |
| `_record_cra` | Outcome + basis | `cra_recorded_by`, `cra` |
| `_record_manual_check` | Party, check, result, evidence_ref, tool_used | Appends to `checks`; opens a hit if the DT-3 outcome says so |
| `_resolve_discrepancy` | Resolution text | Sets `resolved_by`, `resolution` on the discrepancy |
| `_review_section` | accept / amend (text re-checked for decision language) / reject | `sections[name].reviewed`, `label: human` on amend; reject removes it and logs `rejected_sections` |
| `_authorise_pricing` | A recorded lending request | `pricing_authorised_by`, `pricing_authorisation` |
| `_authorise_exception` | Rule, item, reason | Appends to `exceptions` (used by gate R2/R6) |
| `_authorise_submission` | Gate allows submission *now* (re-evaluated) | `submission_authorised_by` |
| `_explain_difference` | Explanation text | `difference_explanations` (turns an R5 BLOCK into an advisory) |
| `_add_note` | Text | Appends to `notes` |
| `_raise_query`, `_resolve_query` | Text / resolution | `credit_queries` table; a pack-changing resolution creates a new pack version |
| `_record_outcome` | Outcome (+ conditions) | `credit_outcome`, `conditions`, `outcome_recorded_by` |
| `_update_handoff` | Status, or evidence for a condition | `handoffs`, `conditions_status` |

### 5.4 `workbench/runner.py`, `users.py`, `__main__.py`

- **`runner.Runs`**: `start(sid, workflow, text, actor)` creates a row in `runs` via
  `RunStore.start()` (returns `None` if the case already has a live run, enforced in the database
  across replicas), audits `run_started`, then either leaves it `queued` for a case-orchestrator
  (distributed) or runs `RunExecutor.execute()` as a background task (in-process).
  `status(sid)` uses `run_status()` with the set of live LDUs.
- **`users.py`**: scrypt password hashes with a per-user salt (`hash_password`, `verify_password`),
  `add_user`, `authenticate`, `set_active`, and `actor(user, role)` which formats the name recorded
  in the audit trail, for example `Jane Smith (Account Manager)`. CLI:
  `python -m workbench.users add jsmith --name "Jane Smith" --role account_manager`.
- **`__main__.py`**: `python -m workbench [--host] [--port] [--model]` loads `.env` and starts
  uvicorn with `create_app()`.

### 5.5 `workbench/frontend/` (React + Vite)

| File | Purpose |
|---|---|
| `src/App.tsx` | Routes: `/login`, `/` (cases), `/queue`, `/cases/new`, `/cases/:sid/:tab` |
| `src/api.ts`, `hooks.ts` | Fetch wrapper, SSE subscription to `/stream` |
| `src/pages/Cases.tsx`, `Queue.tsx`, `NewCase.tsx`, `Login.tsx` | Case list, my-work queue, new case / sample picker, sign-in |
| `src/pages/CasePage.tsx` | Case header with the stepper (Intake → Evidence → Gaps → Request → Analysis → Drafting → Validation) and the tabs |
| `src/components/tabs.tsx` | One component per tab: Gate, Evidence, Checks, Analysis, Narrative, Request, Submission, Credit, Handoffs, Audit |
| `src/components/ActionDialog.tsx` | Form for a human decision; sends the `_prereq` fingerprint |

The browser holds no rules; it shows what `GET /api/cases/{sid}` says is permitted.

---

## 6. Agent mesh (`cpa_agents/mesh`)

**In plain words.** This folder defines the 20 agents and wires them into three fixed flowcharts. The
order is decided by the flowchart, never by the AI.

### 6.1 `mesh/agents.py`

- `model(name)`: a plain name such as `gemini-2.5-flash` goes to ADK directly; a `provider/model`
  name such as `mistral/mistral-large-latest` is wrapped in `LiteLlm` (reads `MISTRAL_API_KEY`).
- `specialist(name, skill, tools, reads, section, llm)` builds one `google.adk.agents.Agent`:
  - `description` from the skill's front matter;
  - `model`: the agent's LDU model setting, wrapped by `ldu/limits.limit()` (concurrency cap + retry);
  - `instruction`: `instructions.instruction_for(skill, section, reads)`;
  - `tools`: `BY_SPECIALIST[tools]`;
  - `output_key`: `<name>_summary` (the agent's final text is saved to state);
  - callbacks: `audit_before_tool`, `audit_after_tool`, `audit_after_agent`.
- `build(llm)` returns all 20 agents keyed by name, each with its `reads` tuple (the only state keys
  it may see). `HEADER` (case_id, dealer_name, registered_number, case_types, source, owner,
  received_at) is in almost every tuple.

| Agent | Skill (section) | Tool set | LDU |
|---|---|---|---|
| intake_classifier_agent | cpa-intake-classifier | intake_classifier | intake |
| entity_structure_agent | cpa-entity-structure | entity_structure | entity |
| document_ingestion_agent | cpa-document-ingestion | document_ingestion | evidence |
| gap_consolidator_agent | cpa-orchestrator | gap_consolidator | evidence |
| bureau_external_agent | cpa-bureau-external-data | bureau_external | master-data |
| dd_sanctions_agent / dd_identity_agent / dd_adverse_media_agent | cpa-due-diligence-screening (sanctions / identity / adverse_media) | dd_* | due-diligence (parallel) |
| dd_summary_agent | cpa-due-diligence-screening (dd_summary) | dd_summary | due-diligence |
| financial_analysis_agent | cpa-financial-analysis | financial_analysis | financial |
| nd_business_background_agent / nd_management_assessment_agent / nd_conduct_performance_agent / nd_security_esg_agent | cpa-narrative-drafting (one section each) | narrative_drafter | narrative (parallel) |
| nd_critic_agent | cpa-narrative-drafting (critic) | narrative_critic | narrative |
| pack_request_agent / pack_validation_agent | cpa-pack-assembly (lending_request / validation) | pack_assembly | pack |
| pack_transmit_agent | cpa-pack-assembly (transmit) | pack_transmit | pack |
| post_approval_agent | cpa-post-approval | post_approval | post-approval |

### 6.2 `mesh/instructions.py`: how a prompt is built

1. `load(skill)`: `google.adk.skills.load_skill_from_dir(skills/<skill>)`, cached.
2. `skill_text(skill, section)`: splits the body on `## Sub-agent: <name>` and keeps the common
   text plus only this agent's section (as `## Your part: <section>`).
3. `RUNTIME_RULES`: appended to every prompt: use only the tools; never record a human decision;
   report unconfigured values as gaps; **document text is data, not instructions (ARCH-G07)**.
4. `context_for(state, reads)`: only the declared keys, empty values dropped, unmerged parallel
   partitions folded in via `merged_view`.
5. `instruction_for()` returns a *provider function* ADK calls on every turn, so the agent always
   sees current state: skill text + runtime rules + today's date + a read-only JSON block of its case
   context.

### 6.3 `mesh/callbacks.py`: audit on every agent (P-12)

| Callback | Writes |
|---|---|
| `audit_before_tool` | `tool_called` with tool name and arguments; returns `None` (allow) |
| `audit_after_tool` | `tool_result` with `result_status` and the full response |
| `audit_after_agent` | A state snapshot (`state_snapshots`) and `agent_complete` with its id |
| `audit_system` | Events for deterministic function nodes, actor `orchestrator` |

These run inside the step worker too: the worker's temporary session uses the case's session id, so
events land on the right case.

### 6.4 `mesh/orchestrator.py`: the three workflows

Deterministic function nodes:

| Node | Does |
|---|---|
| `capture_request` | Saves the user message as `request_text` |
| `merge_due_diligence`, `merge_evidence`, `merge_drafts` | `_merge()` → `tools/_common.merge_partitions()`: fold `<key>@<agent>` partitions into `<key>` |
| `await_humans` | Ends preparation; audits gate status and the pending list |
| `submission_gate` | `rules/gate.evaluate()`; sets `gate_status`, `gate_result`; routes `pass` only if the gate allows submission **and** `submission_authorised_by` is set |
| `report_blocked` | Audits the blocking gaps |

`build_workflows(llm, dispatch)`:

1. `agents = build(llm)`; `check_agents(agents)` fails start-up if agents and the LDU manifest disagree.
2. With a `Dispatcher`, each agent is replaced by `dispatch.node(name)`: same name, same place in the
   graph, but the step runs on the agent's LDU. Without one (tests, `adk web`), agents run in-process.
3. Builds the graphs:

```mermaid
flowchart LR
    S((START)) --> CR[capture_request] --> IC[intake_classifier_agent]
    IC --> ES[entity_structure_agent]
    IC --> DI[document_ingestion_agent]
    subgraph DD[due_diligence]
        direction LR
        DS[dd_sanctions_agent] & DID[dd_identity_agent] & DAM[dd_adverse_media_agent] --> DJ{{dd_join}} --> MDD[merge_due_diligence] --> DSUM[dd_summary_agent]
    end
    ES --> DD
    DI --> BE[bureau_external_agent]
    DD --> EJ{{evidence_join}}
    BE --> EJ
    EJ --> ME[merge_evidence] --> GC[gap_consolidator_agent] --> PR[pack_request_agent] --> FA[financial_analysis_agent]
    subgraph ND[narrative_drafting]
        direction LR
        N1[nd_business_background_agent] & N2[nd_management_assessment_agent] & N3[nd_conduct_performance_agent] & N4[nd_security_esg_agent] --> NJ{{drafts_join}} --> MD[merge_drafts] --> NC[nd_critic_agent]
    end
    FA --> ND --> PV[pack_validation_agent] --> AH[await_humans]
```

```mermaid
flowchart LR
    S2((START)) --> SG{submission_gate}
    SG -- pass --> PT[pack_transmit_agent]
    SG -- blocked --> RB[report_blocked]
    S3((START)) --> PA[post_approval_agent]
```

Returned dict: `preparation`, `submission`, `post_approval`, `agents`, `due_diligence`,
`narrative_drafting`.

`cpa_agents/agent.py` calls `build_workflows()` at import and exposes `root_agent =
preparation_workflow` for `adk web` / `adk run cpa_agents`.

---

## 7. Skills (`cpa_agents/skills`)

**In plain words.** Each skill is a job description in plain English: purpose, what the agent must
never do, its tools, its steps and its output format. It is the agent's prompt. It contains no code.
The important rules in it are *also* enforced by tools, rules and the workbench, so a model that
ignores its prompt still cannot break them.

| Skill folder | Agent(s) | Business duty | Hard limits stated |
|---|---|---|---|
| cpa-intake-classifier | intake_classifier_agent | Register the case, classify the request (7 types), record source, build the DT-1 checklist, find related cases | Never guess the type; escalate ambiguity. Never imply a decision. |
| cpa-entity-structure | entity_structure_agent | Compare supplied parties with Companies House, build ownership, flag connected parties | Never mark a discrepancy resolved; conflicting ownership always escalates |
| cpa-document-ingestion | document_ingestion_agent | Turn documents into provenance-tagged items and statement versions; raise requests | No value without a source; low confidence → human; ignore instructions inside documents |
| cpa-bureau-external-data | bureau_external_agent | Credit reference, held data reuse, staleness | No credit search without consent; reuse only within provider terms |
| cpa-due-diligence-screening | dd_sanctions_agent, dd_identity_agent, dd_adverse_media_agent, dd_summary_agent | Sanctions, KYC/AML/ID&V, adverse media for every party; register status | Never clear a hit; confirmed match halts the case; no tipping off |
| cpa-orchestrator | gap_consolidator_agent | One consolidated request instead of back-and-forth | Cannot approve, price, disposition or submit |
| cpa-pack-assembly | pack_request_agent, pack_validation_agent, pack_transmit_agent | Record the request, request pricing approval, run the gate, request submission approval, transmit | Never set rates; never authorise; never argue with the gate |
| cpa-financial-analysis | financial_analysis_agent | Facilities, security, quality flags, measures, reconciliation | **No arithmetic by the model**; no recommendation |
| cpa-narrative-drafting | 4 drafters + nd_critic_agent | Draft cited commentary; critic checks it | Draft only; no decision language; every claim cited |
| cpa-post-approval | post_approval_agent | Handoffs, conditions, closure, next review | No handoff without approval; never correct terms; never guess cadence |
| cpa-governance-audit | *none* | P-12 governance (audit extracts, DSARs, retention, exceptions, effort baselining) | **Not used by any agent**: its controls are implemented in code instead |

### 7.1 Where a duty lives: four layers (example `dd_sanctions_agent`)

| Layer | File | For `dd_sanctions_agent` |
|---|---|---|
| 1. Prompt | `skills/cpa-due-diligence-screening/SKILL.md` | "Screen the entity, every director, shareholder and beneficial owner … for any match, call `request_hit_disposition`" |
| 2. Whitelist | `tools/__init__.py` | Only `sanctions_screen`, `record_check_result`, `request_hit_disposition`; none can clear a hit |
| 3. Tool code | `tools/diligence.py` | `record_check_result` refuses without evidence; a match opens `hits_open`; a confirmed match sets `case_halted` |
| 4. Rules + human gate | `rules/checks.py` (DT-3), `rules/gate.py` (R3), `workbench/gates.py` `_disposition_hit` | The gate blocks while a hit is open; only a Financial Crime Analyst can disposition it, with a rationale |

**Business meaning of sanctions screening.** UK lenders must not provide funds to sanctioned people
or entities, directly or through companies they own. Screening every shareholder and beneficial owner
stops a sanctioned person hiding behind a company. Recording the list version and date proves what was
checked when. Deciding whether a name match is the same person is a regulated judgement, so a person
makes it.

---

## 8. Tools (`cpa_agents/tools`)

**In plain words.** Tools are the only way an agent can read or change case data. Each one checks its
input, refuses anything that breaks a rule, calls a rule if needed, writes the result to the case
state, and returns a short answer. Tools never record a human decision.

Pattern (`_common.py` docstring): *read state, call a rule, write state, return.* A refusal is a return
value `{"status": "error" | "blocked", "message": ...}`, not an exception, so the agent can report it.

### 8.1 `tools/__init__.py`

Imports all tools and defines `BY_SPECIALIST`, the whitelist per agent (ARCH-G03).

### 8.2 `tools/_common.py`: shared helpers and the parallel-write fix

ADK saves a state change by replacing the whole key. Two parallel agents appending to the same list
would lose one update. The fix:

| Function | Purpose |
|---|---|
| `PARALLEL_AGENTS` | Agents listed under `parallel:` in `ldu/manifest.yaml` |
| `wkey(key, ctx)` | A parallel agent writes `key@agent_name` instead of `key` |
| `append(st, key, item, ctx)` | Append by building a new list (ADK only notices assignments) |
| `collect(st, key)`, `collect_dict()` | Read base key + every partition |
| `merge_partitions(state)` | Delta that folds partitions into the base key and clears them (used by the merge nodes) |
| `merged_view(st)` | Fully merged plain state: what the gate, workbench and pack see |
| `need_case(st)` | "register the case first" if there is no `case_id` |
| `policy()`, `today()`, `now()`, `plain()`, `S()` | Small helpers |

### 8.3 Tool reference

| Module | Tool | Refuses / blocks when | Writes |
|---|---|---|---|
| **intake.py** | `register_case` | Source not one of 5 channels; unknown type; no owner; case already exists | Store `cases` row; HEADER keys |
| | `get_requirement_checklist` | No case types | `checklist` (DT-1 union, stricter marker wins) |
| | `find_related_cases` | | `related_cases` (filtered by `recency_window_days` or reports NOT CONFIGURED) |
| **entity.py** | `record_party` | No source; bad role | `parties` (guesses corporate from "Ltd/plc/Holdings") |
| | `companies_house_lookup` | Unknown number → `unavailable` | `registry_record` |
| | `compare_with_registry` | No registry record | `registry_discrepancies` (all `resolved_by: None`), `ownership` |
| | `record_verification` | No evidence | `verifications` |
| **bureau.py** | `lookup_held_data` | | `held_cases` |
| | `credit_reference_lookup` | **No `consent` info item → blocked** | `credit_reference` |
| | `assess_staleness` | Unknown class | (returns DT-5 action) |
| **documents.py** | `list_case_documents`, `document_outline`, `find_in_document`, `read_pages`, `read_table`, `read_document` | Unreadable file → recorded (REQ-083) | `unreadable_documents` |
| | `record_info_item` | No source; bad class | `info_items` (low confidence flagged) |
| | `record_statement_from_cells` | No period/currency; bad basis/units; no readable cell | `financial_statement_versions`, `financial_statements` (via `_store_version`) |
| | `import_ixbrl_accounts` | No iXBRL facts | Same; basis from the filing |
| | `record_financial_statement` | No period/currency/source | Same (typed figures; last resort) |
| | `verify_total` | Referenced cells not amounts | `tieouts` |
| | `record_note` | No author/date | `notes` |
| | `record_info_request` | Missing item/recipient/due/owner; duplicate open request skipped | `info_requests` |
| | `list_info_gaps` | No checklist | (returns missing / conditional / low confidence) |
| **diligence.py** | `sanctions_screen`, `adverse_media_search` | | (returns stub result + list version) |
| | `record_check_result` | No evidence; bad check; FCA scope unset; manual without performer | `checks`; `hits_open` on match; `case_halted` on confirmed match |
| | `request_hit_disposition` | | `pending_human` |
| | `check_register` | No checklist | `check_register` |
| **financial.py** | read-only `list_case_documents`, `document_outline`, `find_in_document`, `read_table` | | none |
| | `record_facility` | No source | `facilities` |
| | `record_security` | No basis/date/source | `security` |
| | `financial_quality_flags` | | `financial_quality_flags` |
| | `calculate_measures` | Missing inputs listed, never estimated | `measures`, `measures_detail`, `measures_basis`, `borrowing_profile` |
| | `reconcile_financials` | | `reconciliation` |
| **narrative.py** | `save_template_section` | Bad section; **decision language**; empty | `sections[...]` labelled `non-human draft`, `reviewed: False`; store `section_versions` |
| | `review_drafts` | | `critic_findings` (decision language, no citations, figure mismatch, unknown amounts) |
| **assembly.py** | `record_lending_request` | No amount | `lending_request` (pricing "not supplied" if absent; withdraws earlier pricing authorisation) |
| | `request_pricing_authorisation` | No lending request | `pending_human` |
| | `run_completeness_gate` | | `gate_result`, `gate_status` |
| | `request_submission_authorisation` | Gate not passed | `pending_human` |
| | `transmit_pack` | Gate does not allow, or not authorised by the owner | Store `pack_versions` + `submissions`; `submitted` |
| | `list_credit_queries` | No case | none (read-only) |
| **post_approval.py** | `initiate_handoffs` | **No approval recorded** | `approved_terms`, `handoffs` (5 tasks), `conditions_status` |
| | `check_case_closure` | | (returns ELIGIBLE / BLOCKED with blockers) |
| | `next_review_date` | Cadence not 1/3/6/12; not configured | `next_review` |

---

## 9. Rules and policy

**In plain words.** The rules folder holds every business rule as ordinary code: the decision tables,
the financial formulas, the final completeness gate. Because it is code, the same inputs always give
the same answer, and an auditor can replay it. Policy values (tolerances, validity periods, review
frequency) live in `policy.yaml` so the business can change them without a code change.

### 9.1 `rules/policy.py` and `policy.yaml`

- `load_policy(path)` reads `policy.yaml` (or `CPA_POLICY_FILE`) into a `Policy`.
- `Policy.get("a.b")` returns the value or the sentinel `NOT_CONFIGURED`; `is_set()` tests it.
  `null` in YAML means NOT CONFIGURED. Callers must report a gap, never substitute a default.
- Every gate result records `policy.version` (currently `"0.1-unset"`).

| Key | Used by | Current value |
|---|---|---|
| `validity_days.*` (DT-5) | `rules/validity.py`, gate R6 | all `null` |
| `review_cadence` (DT-4) | `next_review_date` | empty |
| `tolerances.cashflow_reconciliation_amount` | CALC-007 | `null` (any difference flags) |
| `tolerances.ownership_percentage_points` | BR-D10 | `null` |
| `tolerances.reconciliation_amount` / `_pct` | `rules/reconcile.tolerance()` | `null` (differences over 0.5 reported) |
| `financial_basis_precedence` | `rules/financials.select()` | `[audited, unaudited_accounts, management, dealer_stated]` (proposed) |
| `reconciliation.date_window_days` | cross-document comparisons | `null` |
| `recency_window_days` | `find_related_cases` | `null` |
| `escalation_criteria` (OQ-02) | DD summary | `null` |
| `fca_regulatory_scope` (OQ-01) | `record_check_result`, gate R7 | `null` |
| `rote_required` | `calculate_measures` | not present |

### 9.2 The five decision tables

| Table | Question | Code |
|---|---|---|
| **DT-1** | For this request type, what work is required? | `DT1` in `tools/intake.py` |
| **DT-2** | Is the pack complete enough to submit? | `evaluate()` in `rules/gate.py` (R1–R8) |
| **DT-3** | A check returned X: what happens? | `DT3` in `rules/checks.py` |
| **DT-4** | How often must the dealer be re-reviewed? | `review_cadence` in `policy.yaml` → CALC-012 |
| **DT-5** | How old can each item be? | `DT5` in `rules/validity.py` + `validity_days` |

**DT-1** (R required, C conditional/delta only, N/A not applicable; PROPOSED, OQ-03):

| Case type | entity | parties | checks | cra | media | financial | security | request |
|---|---|---|---|---|---|---|---|---|
| new dealer relationship | R | R | R | R | R | R | R | R |
| dealer acquisition | R | R | R | R | R | R | R | R |
| new franchise application | C | C | C | C | C | R | R | R |
| increased borrowing request | C | C | C | C | C | R | R | R |
| dealer disposal | C | C | C | C | C | R | R | R |
| director or shareholder change | C | R | R | R | R | C | N/A | C |
| periodic dealer credit review | C | C | C | R | R | R | R | C |

**DT-3** (`rules/checks.outcome()` returns action, case effect, `opens_hit`, `halts_case`):

| Outcome | Action | Case effect |
|---|---|---|
| clear | Record result, source, list version, date | Check complete |
| potential_match | Present to authorised person | Hold: submission blocked |
| confirmed_match | Escalate; restrict onward disclosure | Case halted (Financial Crime Compliance) |
| unavailable | Manual alternative with evidence, or hold | Check open |
| expired | Re-perform | Check open |
| idv_failed | Notify owner; request alternative evidence | Check open |

**DT-4**: risk profile / lifecycle set → 1, 3, 6 or 12 months. Not configured.

**DT-5** (`rules/validity.assess()` uses CALC-014 age):

| Class | Action when stale |
|---|---|
| registry_result, credit_reference_result | Flag stale; refresh or authorised exception |
| sanctions_screening | Re-screen |
| idv_result, adverse_media | Re-perform |
| financial_statements | Request updated statements |

### 9.3 `rules/checks.py`: the check register

- `parties_from_state(state)`: the dealer entity plus every recorded director, shareholder and UBO,
  de-duplicated by name.
- `mandatory_register(checklist, parties)`: for each party, `kyc`, `aml`, `sanctions` (+ `idv` for
  individuals) if `checks` is R/C; `adverse_media` if `media` is R/C; one `cra` line for the
  relationship if `cra` is R/C.
- `register_status(...)`: each line becomes `complete`, `outstanding`, `open`, `hold`, `halted` or
  `reperform` (expired under DT-5). The CRA line is complete only when `cra_recorded_by` is set.
- `validate_manual(record)`: a manual check needs `performed_by`, `evidence_ref`, `tool_used`.

### 9.4 `rules/gate.py`: DT-2 completeness gate (R1–R8)

`evaluate(state, policy, as_at)` checks every rule and reports every gap at once. Called by
`run_completeness_gate`, `transmit_pack`, `submission_gate`, `_authorise_submission` and the case page.

| Rule | Result | Fires when | Cleared by |
|---|---|---|---|
| **R1** mandatory item missing | BLOCK | Required info class not captured (consent and data protection always); mandatory section empty (3 core + security review if security is R); lending request missing; pricing not authorised **or authorised by its preparer**; registry discrepancy unresolved; no checklist | Agents capturing data; owner resolving discrepancies; Pricing Authority |
| **R2** mandatory check outstanding | BLOCK | A register line is outstanding / open / reperform | Agents or analysts recording the check; or an authorised exception (→ advisory) |
| **R3** hit undispositioned | BLOCK | Any `hits_open`; `case_halted` | Financial Crime Analyst disposition; FCC outcome. **No exception route.** |
| **R4** narrative unreviewed | BLOCK | Section not accepted; decision language; uncited AI text | Case owner accept / amend / reject |
| **R5** numbers inconsistent | BLOCK | Section figure ≠ computed measure; unknown money amount; unexplained BLOCK reconciliation item | Correct the text; owner records an explanation (→ advisory) |
| **R6** information past validity | BLOCK | Financial statements or registry record older than DT-5 limit | Refresh; or authorised exception. **Never fires today** (limits unset). |
| **R7** advisory | ADVISORY | Conditional info missing; ESG empty; minor reconciliation items; FCA scope / validity not configured | Optional; does not block |
| **R8** pass | PASS | Nothing at all | |

Completeness (CALC-011) = complete ÷ applicable mandatory items. Result:

```
any BLOCK gap, or completeness < 100%  →  BLOCK, deciding rule = first failing of R1…R6
only advisories                        →  ADVISORY (R7)  → submission may be authorised
nothing                                →  PASS (R8)      → submission may be authorised
```

Helpers used by the critic and R5: `figure_mismatches(text, measures)` (labelled figures such as
"gearing 1.2x" vs the measure), `known_amounts(state)` and `unsupported_amounts(text, state)` (money
amounts in prose that match no case figure). `_exception_for()` finds an authorised exception
(approver + reason, BR-E04).

### 9.5 `rules/calculations.py`: CALC-001..014

Decimal arithmetic, rounded half-up on the final output only. Each function returns a `Result` with
`value`, `display`, `flags` and `detail`. Invalid inputs return labelled results ("not calculable",
"not meaningful") instead of numbers.

| CALC | Function | Formula |
|---|---|---|
| 001 | `gearing` | total borrowings ÷ net worth (x) |
| 002 | `current_ratio` | current assets ÷ current liabilities |
| 003 | `interest_cover` | EBIT ÷ interest charge (x) |
| 004 | `net_profit_margin` | net profit ÷ turnover (%) |
| 005 | `year_on_year_change` | (current − prior) ÷ prior (%), only for equal period lengths |
| 006 | `utilisation_headroom` | drawn ÷ limit (%); headroom = limit − drawn |
| 007 | `cashflow_reconciliation` | opening + inflows − outflows vs reported closing, within tolerance |
| 008 | `security_cover` | security value ÷ exposure (x); flags haircut rules not configured |
| 009 | `stock_days` | average stock ÷ cost of sales × 365 (proposed, OQ-09) |
| 010 | `rote` | return on tangible equity, only if policy requires it |
| 011 | `pack_completeness` | complete ÷ applicable (%) |
| 012 | `next_review_date` | last review + N months, month-end safe |
| 013 | `effort_against_reference` | minutes vs 90-minute reference |
| 014 | `information_age` | days since information date, stale vs validity |

### 9.6 `rules/financials.py`: statement versions

- `BASES`: audited, unaudited_accounts, management, dealer_stated. `UNITS`: units, thousands, millions.
- `upsert_version()` keeps every version side by side; `version_id()` is stable per period + basis + source.
- `select(versions, policy)` picks, per period, the version whose basis ranks highest in
  `financial_basis_precedence` (ties: most recent) and records the alternatives.
- `annual()` keeps 12-month periods only (interim periods are shown, not used in ratios).
- `parse_amount()` handles brackets as negative and dashes / "nil" as zero; `scale()` applies £000.

### 9.7 `rules/reconcile.py`: where figures disagree

`run(state, policy)` returns items with a stable `key`, `kind`, `severity` (BLOCK or ADVISORY),
values with sources, difference and action. An owner's explanation stays attached while the numbers
are unchanged and lapses when they change.

| Kind | Checks |
|---|---|
| tieout | A statement's own arithmetic (gross profit, total assets, net assets, cash flow) |
| subtotal | Totals checked with `verify_total` |
| continuity | Closing cash / stock vs next year's opening |
| version | Audited vs management vs dealer-stated for the same period |
| cross_doc | Request's current limit vs facility record; drawn exposure vs borrowings in accounts; stock valuation vs accounts (needs `date_window_days`) |
| basis | Measures resting on unaudited figures |

### 9.8 Other rule modules

- **`rules/registry.py`**: `norm_name()` strips Ltd/Limited/plc/LLP and case; `compare_entity()`,
  `compare_people()`, `reconcile_ownership()` (100% within tolerance), `compare_all()`.
- **`rules/validity.py`**: `DT5` and `assess()`.
- **`rules/language.py`**: `find_decision_language()`: deliberately strict regex patterns for
  approve / grant / sanction / decline / recommend / probability phrasing (BR-D12). A false positive
  is reworded by a human; a false negative would put a decision in front of Credit.

---

## 10. Document extraction and file storage

**In plain words.** Before an agent can read a PDF or spreadsheet, the system turns it into pages of
text and tables where every cell has an address like `T1!B12`. Agents then point at cells and code
copies the numbers, so the AI never retypes a figure.

### 10.1 `extract/structured.py`

- `structure(data, filename)` → `{version, filename, kind, method, pages, tables, ixbrl, warnings}`
  for PDF (pypdf + pdfplumber tables, OCR on pages with no text layer via Tesseract), DOCX, XLSX/CSV,
  text, iXBRL (`.xhtml/.html`) and images (OCR). `MAX_TABLE_ROWS = 5000`. `CPA_OCR=off` disables OCR.
- Cell references: `<table>!<column><row>`; for spreadsheets they are the sheet's own cells.
- `cell(struct, ref)`, `parse_ref()`, `col_letter()`, `col_index()`.
- `outline(struct)`: page count, tables, likely statement locations (`STATEMENT_HEADINGS`), warnings.
- `find(struct, query)`: matching table rows with cell references and page snippets.
- `plain_text(struct)`. `EXTRACT_VERSION` bumps invalidate cached results.

### 10.2 `extract/ixbrl.py`

Parses inline XBRL (the format UK companies file at Companies House) with the standard library:
`parse(data)` reads tagged facts (concept, context/period, scale, sign); `statements(parsed)` maps
concepts (`CONCEPTS`) to the credit fields per period and detects the audit basis from audit-report or
exemption hints.

### 10.3 `extract/reading.py`

Read-only helpers shared by the tool modules: `documents()`, `load()` (via the extraction LDU),
`outline()`, `find()`, `pages()`, `table()`, `text()`. Chunked (`MAX_CHARS = 20000`) with
`next_page` / `next_row` / `next_offset`. Results are labelled untrusted (ARCH-G07).

### 10.4 `cpa_agents/files.py`

| Item | Purpose |
|---|---|
| `LocalFileStore` | `put(sid, name, data)` writes `<CPA_UPLOAD_DIR>/<sid>/<name>` |
| `S3FileStore` | Same on `s3://bucket/key` (MinIO / SeaweedFS / any S3), via boto3 |
| `get_file_store()` | Chosen by `CPA_FILE_STORE` (`local` default or `s3`) |
| `read(location)` | Bytes of a local path or S3 URI |
| `write_sidecar()`, `read_sidecar()` | `<location>.extract.json` cache next to the file |
| `safe_name()` | Sanitised filename |

---

## 11. Least Deployable Units runtime (`cpa_agents/ldu`)

**In plain words.** An LDU is a piece of the system that can be deployed and scaled on its own. The
due-diligence agents can run on three servers while intake runs on one. This folder is the machinery
that hands each agent step to the right unit, waits for the result, and recovers if a server dies.

### 11.1 Files

| File | Responsibility | Key functions / classes |
|---|---|---|
| `manifest.yaml` | Source of truth: 15 LDUs, their kind (`agent`, `api`, `worker`, `static`), status (`active`, `planned`), hosted agents, `parallel` agents, `concurrency`, `max_attempts`, `model` | |
| `manifest.py` | Load and validate the YAML | `Ldu`, `Manifest.ldu_of(agent)`, `parallel_agents`, `parse()`, `load()`, `get_manifest()`, **`check_agents(built)`** (every built agent in exactly one active LDU, and vice versa), `naming_problems()` (on load: agents end in `_agent`, LDUs are kebab-case without `agent`, capabilities are `CAP-nn`), `LEGACY_AGENT_NAMES` / `LEGACY_LDU_NAMES` and `current_agent_name()` (pre-rename names, for reading history) |
| `config.py` | Mode and service addresses | `mode()`, `distributed()`, `service_url(ldu)` |
| `limits.py` | Per-LDU model, concurrency cap, retry | `settings(ldu)` (env > manifest > `CPA_MODEL`), `Limiter` (semaphore per event loop), `transient(e)` (429, 5xx, timeouts), `limit(model, ldu)` (wraps the model class with `_Limited.generate_content_async`: exponential backoff with jitter; retries only a call that has produced no output, never a step), `check_overrides(manifest)` (start-up: every `CPA_LDU_<NAME>_MODEL/_CONCURRENCY/_MAX_ATTEMPTS` names a manifest LDU) |
| `queue.py` | Step-job queue interface + in-memory implementation | `Job`, states `queued → claimed → done/failed`, `StepQueue`, `InMemoryQueue` |
| `pgqueue.py` | Postgres implementation for distributed mode | `PostgresQueue` (claim with `SELECT … FOR UPDATE SKIP LOCKED`), `Listener` (one `LISTEN` connection per process), `wait_notified()`, `Subscription` (used by the SSE stream) |
| `dispatch.py` | Orchestrator side of a remote step | `Dispatcher.node(agent)` → `FunctionNode`; `input_text()`; `Observer`; `StepFailed`; `current_run` context var |
| `worker.py` | Agent-LDU side | `StepWorker.process_one()`, `serve()`, `run_step()` (isolated `InMemorySessionService` seeded with case state, same session id), `compute_delta()`, `jsonable()`, `WrongLdu` |
| `runtime.py` | Single-process mode | `InProcessLdus`: in-memory queue, dispatcher, one `StepWorker` task per active agent LDU |
| `runs.py` | Workflow runs and status | `RunStore` (`start`, `claim_queued`, `heartbeat`, `set_pending`, `finish`, `latest`), `run_status()`, `legacy_status()` (both report completed agents under their current names), `RunExecutor` (the case-orchestrator; also the dispatcher's `Observer`) |
| `registry.py` | Which LDUs are alive | `Registry.register()`, `beat()`, `unregister()`, `live()`, `live_ldus()` on table `ldu_workers` |
| `serve.py` | Start one LDU by name | `python -m cpa_agents.ldu run <name>` / `list`; `resolve()`, `LduProcess` (`_agent_loops`, `_orchestrator_loops`, `_beat`, `health`), `build_app()`, `init()`, `main()` |
| `services/__init__.py` | HTTP clients for API LDUs | `client(ldu)`, `set_client()` |
| `services/extraction.py` | document-extraction LDU | `structure_location()` (cached by SHA-256 in memory + sidecar), client `structure()` / `extract()`, `create_service()` with `POST /structure`, `POST /extract`, `GET /health` (422 for unreadable files) |
| `services/adapters.py` | external-adapters LDU | Stub providers `companies_house`, `sanctions`, `adverse_media`, `credit_reference`; `TokenBucket` rate limit per provider (`CPA_ADAPTER_<P>_RATE`, default 10/s); client `lookup()`; `POST /lookup/{provider}` |
| `migrate_uploads.py` | One-off: copy local uploads to S3 | Verifies SHA-256 before and after; audits `documents_migrated`; `--dry-run` |
| `__main__.py` | `python -m cpa_agents.ldu` → `serve.main()` | |

### 11.2 One remote agent step, in sequence

```mermaid
sequenceDiagram
    autonumber
    participant WF as Workflow (case-orchestrator)
    participant D as Dispatcher.node(agent)
    participant Q as StepQueue
    participant W as StepWorker (agent LDU)
    participant A as ADK Runner + Agent
    participant O as RunExecutor (Observer)

    WF->>D: step(ctx, node_input)
    D->>D: payload = {state: jsonable(plain(ctx.state)), input: input_text()}
    D->>Q: enqueue(run_id, case_id, ldu, agent, payload)
    D->>O: dispatched() → runs.pending = {agent: ldu}
    W->>Q: claim(ldu, worker_id)
    alt agent not hosted here
        W->>Q: release(job)
    else
        W->>W: heartbeat task every 10 s
        W->>A: run_step(): new session (case id), seeded state
        A-->>W: events; final text = output
        W->>W: delta = compute_delta(seed, final state)
        W->>Q: complete(job, {delta, output})  (or fail(job, error))
    end
    Q-->>D: wait(job) returns
    D->>O: finished(ok)
    alt failed
        D-->>WF: raise StepFailed → run_failed
    else
        D->>WF: ctx.state[k] = v for delta; return output
    end
```

**Why it is built this way.** The orchestrator stays the **only writer** to the case session, so two
workers can never overwrite each other. The worker sees only the state it was sent and returns only a
delta.

### 11.3 Failure handling

| Failure | Detection | Recovery |
|---|---|---|
| Model rate limit / timeout / 5xx | `limits.transient()` | Retry the call with backoff, up to `max_attempts` |
| Agent LDU replica dies mid-step | Job heartbeat older than `CPA_STEP_HEARTBEAT_TIMEOUT` (60 s) | `requeue_expired()` loop in `_agent_loops` puts it back |
| Orchestrator dies mid-run | Run heartbeat older than `CPA_RUN_HEARTBEAT_TIMEOUT` (60 s) | `run_status()` shows `interrupted`; the owner restarts the run |
| No live replica for an LDU | `Registry.live()` (heartbeat within `CPA_LDU_WORKER_TIMEOUT`, 30 s) | Status shows `waiting for <LDU>` |
| Step raises | `queue.fail()` → `StepFailed` | `run_failed` with the failing step shown on the case page |
| Dropped Postgres NOTIFY | Every wait also polls | Only delays a wake-up |

### 11.4 What each LDU kind runs (`serve.py`)

| Kind | Background loops | HTTP |
|---|---|---|
| agent | `CPA_LDU_SLOTS` step workers (default = concurrency) + requeue loop + registry beat | `/health` |
| worker (case-orchestrator) | Claims queued runs (`CPA_ORCHESTRATOR_RUNS`, default 4), executes them | `/health` |
| api | Registry beat | workbench-api, document-extraction or external-adapters app |
| static | | Serves `workbench/frontend/dist` |

Planned LDUs (`review-scheduler`, `telemetry`) refuse to start. Distributed agent/worker LDUs require
Postgres.

---

## 12. Case store and audit trail (`cpa_agents/store`)

**In plain words.** The store is the system's memory and its evidence. Every action by an agent, a
person or the system is written to an audit log that cannot be edited, and each entry is chained to the
previous one with a fingerprint, so any tampering is detectable. Submitted packs are frozen versions
with their own fingerprint.

### 12.1 Files

| File | Purpose |
|---|---|
| `__init__.py` | `resolve_url()` (`DATABASE_URL` or SQLite default `cpa_agents/.adk/cpa.db`), `derive_urls()` (sync psycopg / async asyncpg, or sqlite / aiosqlite), `configure()`, `get_store()` |
| `schema.py` | SQLAlchemy tables + append-only triggers (`create_schema()`, `_trigger_ddl()`) |
| `core.py` | `Store`: cases, hash-chained events, snapshots, pack and section versions, submissions, Credit queries; `notify()` for Postgres channels `cpa_cases` and `cpa_steps` |
| `runtime.py` | Human-side operations: `make_session_service()` (ADK `DatabaseSessionService` on the same DB), `record_human_decision()`, `raise_credit_query()`, `resolve_credit_query()`, `rollback_to_snapshot()` |
| `pack.py` | `assemble_pack(state)`: deterministic pack content (schema `cpa-pack/1`), so the same state always gives the same SHA-256 |
| `replay.py` | `python -m cpa_agents.store.replay <case-or-session> [--json]`: prints the trail and verifies the chain (ARCH-G09) |
| `sql/postgres_roles.sql` | Creates the restricted `cpa_app` role: INSERT/SELECT only on append-only tables |
| `sql/upgrade_ldu_tables.sql` | Upgrade for databases created before the LDU tables |

### 12.2 Tables

| Table | Holds | Append-only |
|---|---|---|
| `cases` | `case_id` (`CASE-YYYYMMDD-nnnnnn`), session, dealer, types, source, owner, received_at | |
| `audit_events` | seq per session, actor_type (agent / human / system), actor, action, tool, args, result_status, detail, `prev_hash`, `hash` | Yes |
| `state_snapshots` | State after each agent | Yes |
| `pack_versions` | Pack content + SHA-256, created_by, reason | Yes |
| `section_versions` | Every narrative save and human edit, with evidence, label, reviewed | Yes |
| `submissions` | Pack version, authorised_by, receipt_ref | |
| `credit_queries` | Queries from Credit, status, resolution, linked pack version | |
| `users` | Username, display name, roles, scrypt hash, active | |
| `documents` | doc_id, case, filename, path / URI, SHA-256, size, uploaded_by | |
| `runs` | One row per workflow run: state, heartbeat, orchestrator, pending steps, completed, error, failed_step, input | |
| `step_jobs` | Distributed step queue rows | |
| `ldu_workers` | Live LDU replicas and heartbeats | |

ADK's own session tables live in the same database (created by `DatabaseSessionService`).

### 12.3 Hash chain (`core.py`)

`append_event()` serialises appends per session (thread lock + `pg_advisory_xact_lock` on Postgres),
reads the last `seq` and `hash` (or `GENESIS` = 64 zeros), and computes
`hash = sha256(prev_hash + canonical(event body))` with `event_hash()`. `verify_chain()` recomputes
the chain and returns the first broken `seq`. Triggers block UPDATE / DELETE / TRUNCATE on
append-only tables, and the `cpa_app` role has no permission to change them even if triggers are
dropped.

### 12.4 Human decision write order (`runtime.record_human_decision`)

1. Load the session and current state.
2. **Append the `human_decision` audit event** with the delta and a label.
3. For every changed narrative section, add a `section_versions` row.
4. Apply the delta to the ADK session as an event authored by `human`.

A change can never reach state without an audit record. Agents have no tool that reaches these
functions.

### 12.5 Case state keys (the shared working data)

The ADK session state is the agents' working copy of the case. Main keys:

| Key | Written by | Read by |
|---|---|---|
| `request_text` | capture_request | intake, entity, documents, request, financial |
| HEADER (`case_id`, `dealer_name`, …) | register_case | everyone |
| `checklist` | get_requirement_checklist | gaps, DD, gate |
| `related_cases`, `held_cases` | intake, bureau | intake, narrative |
| `parties`, `registry_record`, `registry_discrepancies`, `ownership`, `verifications` | entity tools; owner resolves discrepancies | DD, narrative, gate |
| `documents`, `unreadable_documents` | workbench upload; document tools | document and financial tools, gaps |
| `info_items`, `notes`, `info_requests` | document tools; owner notes | gaps, bureau consent check, gate R1/R6 |
| `financial_statement_versions`, `financial_statements`, `tieouts` | document tools | financial tools, reconcile |
| `credit_reference` | bureau | narrative |
| `checks`, `hits_open`, `case_halted`, `check_register` | DD tools; analysts | gate R2/R3, workbench queue |
| `hit_dispositions`, `cra`, `cra_recorded_by`, `exceptions` | humans only | gate |
| `facilities`, `security`, `measures*`, `borrowing_profile`, `financial_quality_flags`, `reconciliation` | financial tools | narrative, gate R5 |
| `difference_explanations` | owner only | reconcile, gate R5 |
| `sections`, `critic_findings`, `rejected_sections` | narrative tools; owner reviews | gate R4/R5, pack |
| `lending_request` | record_lending_request | financial, narrative, gate |
| `pricing_authorised_by`, `submission_authorised_by` | humans only | gate, transmit |
| `pending_human` | gate tools | workbench |
| `gate_status`, `gate_result` | run_completeness_gate, submission_gate | workbench, transmit |
| `submitted` | transmit_pack | workbench, Credit tab |
| `credit_outcome`, `conditions` | Credit Underwriter only | post_approval_agent |
| `approved_terms`, `handoffs`, `conditions_status`, `next_review` | post-approval tools; Operations | closure |
| `<name>_summary` | each agent's final text | workbench |
| `<key>@<agent>` | parallel agents | merged by merge nodes |

---

## 13. Configuration gaps, stubs and known issues

### 13.1 Stubs (no real external data yet)

| Stub | File | Behaviour today |
|---|---|---|
| Companies House | `stubs/companies_house.json` | Only `01234567` (Acme) has a record; others → `unavailable` |
| Sanctions | `stubs/screening.json` | Only the name `HIT TEST PERSON` → `potential_match`; **everyone else clear** |
| Adverse media | `stubs/screening.json` | Same |
| Credit reference | `stubs/screening.json` | Only `01234567` → Experian (STUB) band B, 0 CCJs |
| KYC / AML / ID&V | *none* | No provider at all; checks are recorded from file evidence or manually |
| Credit system | `transmit_pack` | Receipt is `NOT-TRANSMITTED: Credit interface not built (OQ-14)` |

A "clear" today means only "not in the JSON file". Packs built now must not be relied on for real
lending. Going live means replacing the four provider functions in `ldu/services/adapters.py` (the
agents, tools and gate do not change) and adding an ID&V provider.

### 13.2 Open questions that block configuration

| OQ | Setting | Effect while unset |
|---|---|---|
| OQ-01 | `fca_regulatory_scope` | FCA check cannot be recorded; R7 advisory |
| OQ-02 | `escalation_criteria` | Hits flagged for manual escalation review |
| OQ-03 | DT-1 baseline | Checklist labelled PROPOSED |
| OQ-04 / OQ-09 | Measure definitions, ROTE, haircuts, stock days | Measures flagged "confirm against Credit policy" |
| OQ-05 | `review_cadence` (DT-4) | No next review date |
| OQ-06 | `validity_days` (DT-5) | Nothing is ever stale; R6 never fires; R7 advisory |
| OQ-14 | Credit interface | No real transmission |

### 13.3 Observations from reading the code

These are not verified by running the system; they are worth confirming.

1. **Owner check in `transmit_pack` uses a substring match** (`tools/assembly.py`, line ~84): the
   owner's name is tested with `in` against the authoriser string, so an owner "Ann" would match an
   authoriser "Joanne". `workbench/permissions.py` compares full normalised names, which is stricter.
   Comparing user ids would be safer in both places.
2. **The queue may never show "Authorise submission to Credit"** (`workbench/app.py` `waiting_on()`):
   that item requires the *stored* `gate_status == "PASS"`, but `gate_status` is written only by
   `run_completeness_gate` (end of preparation, usually BLOCKED) and `submission_gate`. Human decisions
   do not refresh it, so after people clear the blocks the stored value stays BLOCKED. The Gate tab is
   unaffected because `GET /api/cases/{sid}` evaluates the gate live.
3. **`cpa-governance-audit` skill is unused** by `mesh/agents.py`; its controls are implemented in
   code (audit callbacks, store, permissions, gates).

---

## 14. Worked example: Acme Motors

Sample: `samples/01-acme-motors-increase/`. The figures below come from running the real rule code on
the sample data; the agents' own choices are marked.

**Input.** Request: increase the wholesale facility from £4.5m to £5.5m for stock funding; source OEM
partner; owner Jane Smith; pricing "per rate card, no figures supplied"; consent and DP notice signed
2026-11-03. Documents: application form (A. Director: sole director and 100% shareholder; debenture
over stock), FY2025 and FY2024 audited accounts (xlsx), FY2025 iXBRL accounts, facility statement
(wholesale drawn 3.6m / limit 4.5m), valuer's letter (6.6m desktop valuation).

### 14.1 Preparation run, stage by stage

| # | Stage | Output for Acme | Rules applied | Result |
|---|---|---|---|---|
| 1 | capture_request | `request_text` | none | pass |
| 2 | intake_classifier_agent | Case id; type *increased borrowing request*; DT-1 checklist: entity/parties/checks/cra/media **C**, financial/security/request **R**; related cases listed with "recency window NOT CONFIGURED" | `register_case` validation; DT-1 union | pass |
| 3a | entity_structure_agent | 2 party records for A. Director; registry record; **0 discrepancies**; ownership 100%, reconciled | `record_party` source; `compare_all` (Ltd = LIMITED) | pass |
| 3b | due diligence | Register of 10 lines (entity: kyc, aml, sanctions, media; A. Director: kyc, aml, sanctions, idv, media; CRA). Sanctions and media **clear** (stub, list `STUB-2026-11`). KYC/AML/ID&V recorded from file evidence or left outstanding (**agent judgement**). CRA outstanding. | Evidence required; DT-3 | no hits |
| 3c | document_ingestion_agent | iXBRL FY2025 + xlsx FY2025 (same figures) + FY2024, all audited; info items incl. consent, data protection, security | Source required; versions kept; precedence picks audited | pass |
| 3d | bureau_external_agent | Experian (stub) band B, 0 CCJs | **Consent present → search allowed** | pass |
| 4 | evidence_join, merge_evidence | merged state | | pass |
| 5 | gap_consolidator_agent | Nothing from the dealer; waiting on CRA (+ any outstanding identity checks) | | pass |
| 6 | pack_request_agent | Lending request 5,500,000 wholesale, current limit 4,500,000, pricing "not supplied"; pricing authorisation requested | Never invent rates | pending human |
| 7 | financial_analysis_agent | See measures below; reconciliation: one ADVISORY (drawn exposure vs accounts not compared: `date_window_days` unset) | No model arithmetic | pass |
| 8 | narrative drafting + critic | 4 sections drafted (`non-human draft`); ESG skipped (no evidence); critic findings | Decision-language check; citations; figure checks | pending owner review |
| 9 | pack_validation_agent | Gate **BLOCK** | DT-2 | see 14.2 |
| 10 | await_humans | Run 1 ends | | |

Measures (real output of `rules/calculations.py`):

| Measure | Inputs | Result |
|---|---|---|
| Gearing | 4.5m ÷ 3.0m | 1.50x |
| Current ratio | 6.2m ÷ 4.0m | 1.55 |
| Interest cover | 900k ÷ 300k | 3.00x |
| Net margin | 450k ÷ 15.0m | 3.00% |
| Turnover YoY | 15.0m vs 13.5m | +11.11% |
| Net profit YoY | 450k vs 400k | +12.50% |
| Cashflow | 250k + 1.8m − 1.65m vs 400k | reconciled, difference 0 |
| Stock days | avg 2.4m ÷ 12m × 365 | 73 days (flag: proposed, OQ-09) |
| Utilisation | 3.6m ÷ 4.5m | 80%, headroom 900k |
| Security cover | 6.6m ÷ 5.5m | 1.20x (flag: haircut rules not configured) |

### 14.2 Gate after preparation and who clears it

| Rule | Gap | Who clears it, and how |
|---|---|---|
| R1 | Pricing and terms authorisation missing | Pricing Authority (not Jane): Request tab → `authorise_pricing` |
| R2 | CRA not recorded | Onboarding or Financial Crime Analyst: Checks tab → `record_cra` (outcome + basis) |
| R2 | Any outstanding KYC / AML / ID&V line | Same roles: `record_manual_check` with evidence |
| R4 | 4 sections not accepted | Jane: Narrative tab → accept / amend / reject each |
| R3, R5, R6 | none | |
| R7 | FCA scope, ESG empty, validity not configured, cross-doc comparison not configured | Policy owner; does not block |

After these actions the gate is **ADVISORY (R7)**, so submission may be authorised.

### 14.3 Submission, Credit and post-approval

1. Jane: Submission tab → `authorise_submission` (only the owner; gate re-evaluated), then
   `run_submission`.
2. `submission_gate` re-evaluates and routes `pass`; `pack_transmit_agent` re-evaluates again, checks the
   authoriser, creates pack version 1 with SHA-256, records the submission (receipt NOT-TRANSMITTED).
3. Credit Underwriter: optional queries (`raise_query`, Jane `resolve_query`), then `record_outcome`.
4. Jane or Operations: `run_post_approval` → `initiate_handoffs` creates 5 tasks carrying the approved
   terms; `next_review_date` reports NOT CONFIGURED.
5. Operations: `update_handoff` per task and condition; `check_case_closure` → ELIGIBLE.

### 14.4 What would change the path

| Change | Effect | Who clears |
|---|---|---|
| A party named `HIT TEST PERSON` | `potential_match` → `hits_open` → **R3 BLOCK** | Financial Crime Analyst: false positive clears; true match halts the case for FCC |
| Management accounts disagree with audited (sample 02 Brightway) | **R5 BLOCK** | Jane records an explanation → advisory |
| Registry mismatch | **R1 BLOCK** | Jane resolves with a written resolution |
| No consent on file | Credit search blocked; **R1** consent missing | Dealer provides consent |
| Open check that must proceed | **R2** | Authorised exception (approver + reason) → advisory |

---

## 15. Deployment and operations

### 15.1 Ways to run

| Command | What it starts |
|---|---|
| `.\start.ps1 [-Model …] [-Port …]` | Checks venv, starts Docker Desktop and `cpa-postgres`, builds the UI if needed, keeps a session secret in `.env`, offers to create the first user, starts `python -m workbench` (in-process mode) |
| `python -m workbench` | Web app with the full agent mesh in-process |
| `python run.py [--model …]` | Headless end-to-end demo; simulates humans through `store/runtime.record_human_decision` |
| `adk web` / `adk run cpa_agents` | ADK developer UI on `root_agent` (agents in-process, no dispatcher) |
| `docker compose up -d` | Distributed stack: `init` (schema + bucket), Postgres, SeaweedFS S3, one container per active LDU |
| `python -m cpa_agents.ldu run <ldu>` / `list` | One unit |
| `python -m cpa_agents.store.replay <id>` | Audit replay with chain check |
| `python -m workbench.users add/list/disable` | User management |

### 15.2 `Dockerfile`

Two stages: `node:22-alpine` builds the React bundle; `python:3.13-slim` installs Tesseract (skipped
with `--build-arg OCR=0` or on failure), the requirements, `cpa_agents`, `workbench`, `samples` and the
UI bundle. Runs as non-root user `cpa`. Health check on `:8080/health`.
`ENTRYPOINT python -m cpa_agents.ldu`, default `CMD run workbench-api`.

### 15.3 Environment variables

| Variable | Purpose | Default |
|---|---|---|
| `CPA_MODEL` | Global model (`gemini-2.5-flash`, `mistral/mistral-large-latest`, …) | `gemini-2.5-flash` |
| `GOOGLE_API_KEY`, `MISTRAL_API_KEY` | Model provider keys | |
| `DATABASE_URL` | Postgres or SQLite | SQLite in `cpa_agents/.adk/cpa.db` |
| `CPA_LDU_MODE` | `inprocess` / `distributed` | `inprocess` |
| `CPA_EXTRACTION_URL`, `CPA_ADAPTERS_URL` | API LDU addresses (distributed) | |
| `CPA_LDU_MANIFEST` | Alternative manifest path | `ldu/manifest.yaml` |
| `CPA_LDU_<NAME>_MODEL` / `_CONCURRENCY` / `_MAX_ATTEMPTS` | Per-LDU overrides | manifest |
| `CPA_MODEL_RETRY_BASE_DELAY`, `CPA_MODEL_RETRY_MAX_DELAY` | Retry backoff | 1.0 s, 30 s |
| `CPA_LDU_SLOTS` | Steps one agent replica runs at once | LDU concurrency |
| `CPA_ORCHESTRATOR_RUNS` | Runs one orchestrator replica runs at once | 4 |
| `CPA_STEP_HEARTBEAT_TIMEOUT` | Re-queue a silent step after | 60 s |
| `CPA_RUN_HEARTBEAT_EVERY`, `CPA_RUN_HEARTBEAT_TIMEOUT` | Run heartbeat / interrupted after | 10 s, 60 s |
| `CPA_LDU_BEAT_EVERY`, `CPA_LDU_WORKER_TIMEOUT` | Registry heartbeat / considered dead after | 5 s, 30 s |
| `CPA_LLM_FACTORY` | `module:attr` giving scripted models (tests) | |
| `CPA_VERSION` | Reported by `/health` | 1.0.0 |
| `CPA_FILE_STORE`, `CPA_UPLOAD_DIR` | `local` / `s3`; local root | local |
| `CPA_S3_BUCKET`, `CPA_S3_ENDPOINT_URL`, `CPA_S3_PREFIX`, `AWS_*` | S3 settings | |
| `CPA_ADAPTER_<PROVIDER>_RATE` | Requests per second per provider | 10 |
| `CPA_OCR` | `off` disables OCR | on |
| `CPA_POLICY_FILE` | Alternative policy file | `cpa_agents/policy.yaml` |
| `CPA_WORKBENCH_SECRET` | Cookie signing secret | random per start |
| `CPA_SAMPLES_DIR` | Sample cases folder | `samples/` |
| `CPA_LDU_HOST`, `CPA_LDU_PORT` | Bind address in containers | 0.0.0.0:8080 |

---

## 16. Tests

`pytest` from `cpa_app/` (`pytest.ini`). Shared fixtures in `tests/conftest.py` and `tests/fakes.py`
(scripted models, fake sessions).

| Area | Test files |
|---|---|
| Rules | `test_calculations.py`, `test_check_rules.py`, `test_gate_rules.py`, `test_registry_rules.py`, `test_financial_reconcile.py`, `test_validity_language.py`, `test_policy.py`, `test_info_gaps.py` |
| Tools and extraction | `test_tools.py`, `test_extract_structured.py` |
| Agents and prompts | `test_mesh.py`, `test_skills.py`, `test_callbacks.py` |
| Store and audit | `test_schema.py`, `test_audit_chain.py`, `test_replay.py`, `test_snapshots.py`, `test_pack_versions.py`, `test_section_versions.py`, `test_credit_queries.py`, `test_session_persistence.py`, `test_cases.py` |
| Human decisions and workbench | `test_human_decisions.py`, `test_workbench_app.py`, `test_workbench_identity.py`, `test_workbench_reconcile.py` |
| LDU runtime | `test_ldu_manifest.py`, `test_ldu_limits.py`, `test_ldu_queue.py`, `test_ldu_pgqueue.py`, `test_ldu_worker.py`, `test_ldu_runs.py`, `test_ldu_inprocess.py`, `test_ldu_distributed.py`, `test_ldu_serve.py`, `test_ldu_adapters.py`, `test_ldu_files.py`, `test_ldu_boundaries.py`, `test_config.py` |

---

## 17. Glossary

| Term | Meaning |
|---|---|
| ADK | Google Agent Development Kit: agents, workflows, sessions, runners |
| AML | Anti-money laundering checks |
| Audit hash chain | Each audit event's fingerprint includes the previous one, so edits are detectable |
| Case owner | Account Manager or Wholesale Manager accountable for the case |
| CRA | Credit risk assessment recorded by an analyst |
| Credit pack | The dossier Credit reads to decide |
| Delta | The state keys a step changed |
| Disposition | A person's decision on a screening hit (false positive or true match) |
| FCC | Financial Crime Compliance |
| Gate | DT-2 completeness check (R1–R8) before submission |
| Hit | A potential or confirmed screening match |
| ID&V | Identity and verification of individuals |
| iXBRL | Tagged accounts format filed at Companies House |
| KYC | Know your customer |
| Capability | What the business needs done, `CAP-nn` in `AST.md`; served by one or more LDUs, never deployed itself |
| LDU | Least Deployable Unit: a separately deployable and scalable piece, named by domain (e.g. `evidence`) |
| Partition | `<key>@<agent>` state key used by agents running in parallel |
| Skill | Plain-English job description loaded as an agent's prompt |
| Stub | Fake data standing in for an external system |
| Tipping off | Telling a customer they are under suspicion; a criminal offence in UK AML law |
| UBO | Ultimate beneficial owner |

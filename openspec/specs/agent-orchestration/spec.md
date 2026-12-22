# agent-orchestration Specification

## Purpose

Runs the specialist agents in a fixed, deterministic order in three workflows separated by human gates. Each agent sees only its own tools and the state keys it needs, parallel agents never lose each other's writes, and runs are tracked so that interruptions are visible.

## Requirements

### Requirement: Three deterministic workflows
The system SHALL provide three workflows. Order, parallelism and routing SHALL be fixed by the workflow graph, not chosen by a model.
- **Preparation:** capture request, intake, entity then diligence in parallel with documents, join, bureau, gaps, lending request, financials, parallel drafts, critic, validation and human review.
- **Submission:** gate check, then transmit or report blocked.
- **Post-approval.**

#### Scenario: Preparation stops for humans
- **WHEN** the preparation workflow finishes validation
- **THEN** it records "awaiting_humans" with the gate status and pending human items, and starts no submission

#### Scenario: Submission routes on the gate
- **WHEN** the submission workflow runs while the gate passes but the owner has not authorised
- **THEN** it takes the "blocked" route, records "submission_blocked", and transmits nothing

### Requirement: Per-agent tool allow-list
Each agent SHALL be given only the tools listed for its specialist role. No agent SHALL have a tool that records a human decision, clears a hit, authorises pricing or submission, or decides on credit.

#### Scenario: Narrative drafter tools
- **WHEN** the narrative drafter agent is built
- **THEN** its only tool is the save-section tool

### Requirement: Per-agent context restriction
Each agent's instruction SHALL be built from its skill file: the shared text plus only its own sub-agent section, the runtime rules, and the case-state keys it declares it reads. Empty values SHALL be omitted.

#### Scenario: Bureau agent context
- **WHEN** the bureau agent's instruction is rendered
- **THEN** it contains only the case header keys, info_items, registry_record and held_cases from state

### Requirement: Parallel writes are not lost
Agents that run at the same time SHALL write shared list and dict keys to their own partition. A merge step after each join SHALL fold the partitions back into the shared key and clear them. Readers and the gate SHALL see any unmerged partitions as already merged. This SHALL hold whether the parallel agents run in one process or in separate LDU replicas. Which agents write to partitions SHALL be fixed by configuration, not by which agents a process happens to build.

#### Scenario: Two screening agents append checks
- **WHEN** the sanctions and adverse media agents each record a check in parallel
- **THEN** after the merge, the shared checks list contains both records

#### Scenario: Parallel agents in separate processes
- **WHEN** the four narrative drafters run at the same time on different `narrative` replicas, each saving its section
- **THEN** after the merge, all four sections are present, and no replica's session write overwrites another's

### Requirement: One background run per case
The system SHALL run at most one workflow per case at a time, outside the web process, and the run SHALL survive a restart of the web process. It SHALL audit run_started, run_finished and run_failed, with the error and the failing step. Status SHALL be one of running, waiting, not started, finished, failed or interrupted. A waiting status SHALL name the LDU the run is waiting for. A run whose orchestrator stops sending heartbeats for longer than the configured timeout SHALL show as interrupted.

#### Scenario: Concurrent start refused
- **WHEN** a run is started for a case that already has a run in progress, through any web replica
- **THEN** the request is refused with HTTP 409

#### Scenario: Web process restart mid-run
- **WHEN** the web process restarts during a preparation run
- **THEN** the run carries on, and the case status shows "running" once the web process is back

#### Scenario: Orchestrator crash mid-run
- **WHEN** the orchestrator process stops during a preparation run and does not come back within the heartbeat timeout
- **THEN** the case status shows "interrupted", and work up to the last completed agent is kept

### Requirement: Configurable model
The model SHALL be chosen by `CPA_MODEL` or a command-line override. Names with a provider prefix, such as `mistral/mistral-large-latest`, SHALL go through LiteLLM using that provider's key. Plain names SHALL use Gemini.

#### Scenario: Mistral from .env
- **WHEN** `CPA_MODEL=mistral/mistral-large-latest` and `MISTRAL_API_KEY` are set
- **THEN** every agent uses that Mistral model through LiteLLM

### Requirement: Execution controls
In local and distributed workflows the same tool controls SHALL skip eligible covered checks and excluded security work while preserving ESG review.

#### Scenario: Execution controls
- **WHEN** work is covered or excluded
- **THEN** prevent duplicate execution across local and distributed workers.

### Requirement: Shared verification
When document and entity work finish, the system SHALL run the consent-controlled bureau step with the registry result available.

#### Scenario: Shared verification
- **WHEN** document and entity work finish
- **THEN** run the consent-controlled bureau step with the registry result available.

### Requirement: Conditional registry execution order
When both registry activities are conditional the system SHALL finalize registry verification once after party extraction and before screening, independent of model tool order.

#### Scenario: Early or repeated request
- **WHEN** the agent requests registry data before finishing the submission
- **THEN** no provider call occurs until extraction finishes and the system evaluates the final roster against eligible history

#### Scenario: Fully covered screening worker
- **WHEN** every assigned check qualifies for reuse
- **THEN** the system SHALL skip the worker model and audit the coverage while retaining other required work

# Spec Delta

## ADDED Requirements

### Requirement: Audit tab visual workflow trigger and layout
The Audit tab SHALL provide a button in its header that opens a full-width popup dialog with a minimal header, floating bottom-corner zoom controls (defaulting to 85% zoom with a Fit option) and status legend, and a left-to-right visual workflow on a plain theme-aware background (no dotted grid and no node drag-and-drop) with smooth canvas panning and zero overlapping or clipped nodes.

#### Scenario: User opens visual workflow from the Audit tab
- **WHEN** a user opens any case's Audit tab and clicks the Workflow view button
- **THEN** a full-width popup dialog opens at 85% zoom on a plain background with an uncluttered header, distinct symbols for orchestrator, agents, tools, and humans, and smoothly scrollable/pannable access to every node from Case Opened through Post-Approval

#### Scenario: User inspects a node for plain-language details
- **WHEN** a user clicks any orchestrator, agent, human-gate, or post-approval node in the visual workflow
- **THEN** a detail panel opens showing plain-language execution details, tools executed with call counts, timing, and a quick link to the relevant case tab

### Requirement: End-to-end orchestrator, specialist, and live execution tracking
The visual workflow SHALL represent the full backend orchestration—including Credit Pack Orchestrator coordination, Intake and similar-case checks, parallel Evidence and Due Diligence, Narrative Drafting, Readiness Gate, individual Human Reviews, Submission, Credit Decision, and Post-Approval—deriving live status and animations across any case, hiding non-applicable nodes in Live Execution, and auto-updating in real time.

#### Scenario: Agent and tool actively executing
- **WHEN** a preparation, submission, or post-approval workflow is running on a case
- **THEN** the currently executing node shows a pulsing active highlight, its incoming connector animates with moving dashes, and the active tool indicator is highlighted until it finishes

#### Scenario: Human approval updates the diagram live
- **WHEN** an onboarding analyst, financial crime analyst, pricing authority, or case owner completes a pending review, approval, or post-approval item
- **THEN** the corresponding individual human-gate or post-approval node transitions automatically from waiting to completed without a manual page reload

#### Scenario: Non-applicable nodes hidden in Live Execution
- **WHEN** a case has no registry discrepancies, no screening hits, or a declined credit decision
- **THEN** Live Execution hides those non-applicable nodes so only relevant steps appear, while Standard Baseline displays the full simple reference flow

### Requirement: Live Execution and simple Standard Baseline modes
The visual workflow SHALL provide a clean two-way toggle between Live Execution (the case's real-time run) and Standard Baseline (a simple, easy-to-trace reference flow of the standard lifecycle).

#### Scenario: User switches between Live Execution and Standard Baseline
- **WHEN** a user switches to Standard Baseline inside the visual workflow dialog
- **THEN** the canvas displays the clean, simple end-to-end reference flow without live status clutter, and switching back to Live Execution restores the case's live progress

### Requirement: Light and dark mode legibility
All visual workflow elements—including node cards, status highlights, orchestrator/agent/human/tool icons, dashed and solid connectors, floating controls, plain canvas surface, and labels—SHALL maintain clear visual contrast in both light and dark themes.

#### Scenario: User toggles between light and dark themes
- **WHEN** the workbench switches between light mode and dark mode while viewing the visual workflow
- **THEN** all node borders, active glows, connector strokes, icons, and text labels adapt to the active theme and remain clearly legible

### Requirement: Six live Human Gates groups
Stage 9 SHALL group individual reviews under Documents & Verification, Risk & Compliance, Financial Review, Credit Pack Review, Pricing & Terms and Submission Approval. The inspector SHALL link each task to its tab and identify who may act. Existing permissions govern individual users.

#### Scenario: A shared CRA is outstanding
- **WHEN** the risk assessment is outstanding or expired
- **THEN** it counts once, either eligible analyst can act, and Risk & Compliance stays pending until satisfied

#### Scenario: Current evidence and approvals
- **WHEN** checks are reused, excepted, completed or reopened
- **THEN** the workflow and pending work update together, inapplicable checks are omitted and submission reflects current blockers

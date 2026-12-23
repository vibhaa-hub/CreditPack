# Proposal

## Why

The Audit tab currently presents a chronological table of events that is thorough for compliance review, but non-technical users struggle to trace the end-to-end flow of how the Credit Pack Orchestrator, specialist AI agents, tools, and human approval gates work together—or where a case currently stands relative to the standard process. Adding a premium, interactive, n8n-style live workflow diagram inside the Audit tab lets any user immediately trace both the simple standard baseline and the live execution of any case (sample, existing, or newly uploaded external case).

## What Changes

- Add a **Workflow view** button inside the Audit tab header that opens a clean, full-width visual workflow popup dialog with an uncluttered top header (title, 2-way mode switch, close) and floating bottom-corner controls (zoom defaulting to 85% with Fit, and compact live status legend).
- Introduce a declarative, extensible workflow topology (`workflowConfig`) aligned 1-to-1 with the real backend orchestration (`orchestrator.py` and `agents.py`), explicitly covering the **Orchestrator** (request capture, parallel branch merges, gap consolidation, human-gate pause, deterministic submission gate), **Intake & Similar Cases**, parallel **Entity & Due Diligence** (`Entity & Ownership` → Sanctions/Identity/Adverse Media → DD Summary) and **Document Reading & Bureau**, **Lending Request**, **Financial Analysis**, **Narrative Drafting & Critic**, **Readiness Gate**, individual **Human Reviews & Approvals**, **Pack Transmit**, **Credit Decision**, and individual **Post-Approval** nodes—with distinct symbols for orchestrator, agents, tools, and humans.
- Render the left-to-right workflow on a clean **plain theme-aware background** (no dotted grid, no node drag-and-drop) using a true **flexbox stage-column layout** with DOM-measured SVG Bezier connectors and smooth click-and-drag canvas panning so nodes never overlap or clip.
- Provide two clean modes:
  - **Live Execution**: real-time animated node graph showing active orchestrator/agent/tool execution (pulsing highlight, spinning active tool indicator, animated dashed connectors), completed steps, human-waiting gates, and blocked/error states—hiding non-applicable nodes for that case.
  - **Standard Baseline**: clean, simple reference ("thumb rule") diagram of the full end-to-end flow.
- Auto-update in real time via the existing SSE case stream (`useCaseStream`) and live audit polling until post-approval completes, with high-contrast light and dark mode styling and a slide-over detail drawer on node click.

## Capabilities

### New Capabilities
<!-- None — this extends the existing workbench-ui capability -->

### Modified Capabilities
- `workbench-ui`: Add the Audit tab interactive visual workflow diagram requirement (orchestrator + specialist live execution, simple standard baseline, zero-overlap layout with 85% default zoom and canvas panning, live auto-updates, light/dark contrast, and declarative extensibility).

## Impact

- **Frontend only** (`cpa_app/workbench/frontend/src/`):
  - `src/components/workflow/workflowConfig.ts`
  - `src/components/workflow/workflowState.ts`
  - `src/components/workflow/WorkflowCanvas.tsx`
  - `src/components/workflow/AuditWorkflowModal.tsx`
  - `src/components/AuditTab.tsx`
- **Zero backend or API changes**: consumes existing `/api/cases/{sid}`, `/api/cases/{sid}/audit`, and `/api/cases/{sid}/stream` endpoints.
- **Zero new npm runtime dependencies**.

## Stage 9 extension
Expose the six approved Human Gates groups and individual task permissions through existing case and queue endpoints.

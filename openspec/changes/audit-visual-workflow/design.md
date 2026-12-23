# Design

## Context

See [proposal.md](proposal.md) for motivation. The real backend orchestration in `cpa_app/cpa_agents/mesh/orchestrator.py` and `agents.py` runs deterministic **Orchestrator** steps (`capture_request`, `merge_due_diligence`, `merge_evidence`, `merge_drafts`, `await_humans`, `submission_gate`, `report_blocked`) alongside specialist agents (`intake_classifier_agent`, `entity_structure_agent`, `dd_sanctions_agent`, `dd_identity_agent`, `dd_adverse_media_agent`, `dd_summary_agent`, `document_ingestion_agent`, `bureau_external_agent`, `gap_consolidator_agent`, `pack_request_agent`, `financial_analysis_agent`, `nd_*_agent` + `nd_critic_agent`, `pack_validation_agent`, `pack_transmit_agent`, `post_approval_agent`) and human gates.

## Goals / Non-Goals

**Goals:**
- Guarantee **zero overlapping or clipped nodes** by using a real flexbox stage-column layout and measuring actual rendered card bounds (`ResizeObserver`) to draw exact port-to-port SVG Bezier connectors with directional arrowheads.
- Default zoom to **85%** (`0.85`), with smooth **click-and-drag canvas panning** (viewport navigation, not node drag-and-drop), wheel zoom, and a 1-click **Fit** button.
- Keep the popup header ultra-clean (title + 2-way **Live Execution** | **Standard Baseline** switch + Close) and place compact frosted-glass zoom controls (bottom-right) and live legend (bottom-left) as floating canvas pills.
- Clearly distinguish **Orchestrator**, **AI Agent**, **Tool**, and **Human Gate** nodes with appropriate icons and subtle category styling, while keeping **Standard Baseline** clean and simple.
- Stay 100% declarative (`workflowConfig.ts`) and data-driven (`workflowState.ts`) across all cases in both light and dark modes.

**Non-Goals:**
- No Compare split view (removed per user preference for a cleaner, less congested UX).
- No dotted grid background and no node drag-and-drop.
- No backend API or database schema changes.

## Decisions

1. **Flexbox Stage Columns + DOM-Measured SVG Connectors (`WorkflowCanvas.tsx`)**
   - *Decision:* Render stages as a horizontal flexbox row (`display: flex; gap: 80px; align-items: center`), with each stage as a vertical flexbox column (`display: flex; flex-direction: column; gap: 18px; justify-content: center`). Attach refs to each rendered card and recompute SVG Bezier paths from actual `offsetLeft`/`offsetTop`/`offsetWidth`/`offsetHeight` via `useLayoutEffect` + `ResizeObserver`.
   - *Rationale:* Eliminates height-estimation bugs permanently—cards can never overlap or push out of bounds regardless of text wrapping, zoom level, or dynamic node hiding.

2. **Accurate Orchestrator + Specialist Graph (`workflowConfig.ts` & `workflowState.ts`)**
   - *Decision:* Map every real backend actor (`orchestrator` system events, `dd_*_agent`, `nd_*_agent`, `pack_transmit_agent`, `gap_consolidator_agent`, etc.) to clear, human-readable workflow nodes so nothing is missed—especially the Orchestrator's request capture, parallel merges, gap consolidation, human-gate handoff, and submission gate.
   - *Rationale:* Matches `orchestrator.py` and `agents.py` 1-to-1 while rolling repetitive sub-agent/tool calls into crisp counts and a slide-over detail drawer so the canvas remains airy and scannable.

3. **Minimal Header + Floating Bottom Controls + Smooth Canvas Panning (`AuditWorkflowModal.tsx`)**
   - *Decision:* Keep the Dialog header to one clean row (case title, Live/Baseline toggle, Close). Place floating bottom-left legend pill (Live mode only) and bottom-right zoom/fit pill (`-`, `85%`, `+`, `Fit`). Support pointer click-drag panning on the canvas background and `Ctrl`/wheel zoom.
   - *Rationale:* Gives the workflow maximum viewport real estate and a polished n8n/Figma feel.

## Risks / Trade-offs

- **[Risk] SVG connectors lagging briefly during font load or dynamic resize** → **Mitigation:** Recompute connector coordinates inside `ResizeObserver` on the canvas container plus on `mode` and `visibleNodeKey` changes.
- **[Risk] Long workflows needing horizontal travel at 85% zoom** → **Mitigation:** Smooth click-drag panning anywhere on the canvas + 1-click **Fit** button that computes exact fit-to-viewport zoom.

## Stage 9 extension
The approved extension adds a read-only projection to the existing API. The original frontend-only constraint applies to the initial diagram. Use the current gate, financial review and permissions on each refresh. Keep all writes in existing forms. Group by activity and show roles per task. One action can have several eligible roles. Keep Credit decisions and post-approval separate.

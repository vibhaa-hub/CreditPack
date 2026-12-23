# Tasks

## 1. Accurate Orchestrator + Specialist Config & Live State Engine

- [x] 1.1 Update `cpa_app/workbench/frontend/src/components/workflow/workflowConfig.ts` to model the complete, accurate end-to-end CreditPack graph from `orchestrator.py` & `agents.py` (including Orchestrator steps, Intake & Similar Cases, parallel Entity/Due Diligence & Document/Bureau branches, Gap Consolidation, Lending Request, Financial Analysis, Narrative Drafting & Critic, Readiness Gate, individual Human Reviews, Submission Gate & Pack Transmit, Credit Decision, and Post-Approval) with clear orchestrator/agent/human/tool icons; verify with `npm run typecheck`.
- [x] 1.2 Update `cpa_app/workbench/frontend/src/components/workflow/workflowState.ts` to derive live execution states for Orchestrator system events (`request_captured`, `merge_*`, `awaiting_humans`, `submission_gate`, `submission_blocked`), all specialist and sub-agents (`dd_*_agent`, `nd_*_agent`, `pack_transmit_agent`, etc.), individual human gates, and post-approval across all cases, hiding non-applicable nodes in Live Execution; verify with `npm run typecheck`.

## 2. Zero-Overlap Premium Visual Canvas & Minimal Popup Modal

- [x] 2.1 Redesign `cpa_app/workbench/frontend/src/components/workflow/WorkflowCanvas.tsx` using true flexbox stage columns + `ResizeObserver`-measured port-to-port SVG Bezier connectors with arrowheads (guaranteeing zero overlap/clipping), smooth click-and-drag canvas panning, clean plain light/dark background, executive card polish, distinct symbols for orchestrator/agents/humans/tools, and a simple uncluttered Standard Baseline card mode; verify with `npm run typecheck`.
- [x] 2.2 Redesign `cpa_app/workbench/frontend/src/components/workflow/AuditWorkflowModal.tsx` with an ultra-clean minimal header (title, 2-way Live Execution / Standard Baseline toggle, close — Compare view removed), floating bottom-left legend pill (Live mode) and bottom-right zoom/Fit pill defaulting to 85%, and a sleek slide-over node inspector; verify with `npm run typecheck`.

## 3. Verification & Spec Validation

- [x] 3.1 Run `npm run build` (`tsc -b && vite build`) in `cpa_app/workbench/frontend` and confirm zero TypeScript or bundler errors.
- [x] 3.2 Run `openspec validate "audit-visual-workflow"` to confirm all OpenSpec artifacts pass validation.

## 4. Human Gates
- [x] 4.1 Derive six live groups and role-aware tasks, connect the inspector and queue, and verify permissions, transitions, build and specs.

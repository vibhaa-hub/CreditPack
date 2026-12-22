## Context
Local and distributed tools share JSON state. DT-1 combines R before C before N/A.
## Goals / Non-Goals
Keep existing approvals, hit handling and separation of duties. Never infer identity by name alone or infer approval from an outcome label.
## Decisions
Select the latest eligible verified registration by approval date and case sequence. Bind to submitted pack and live handoffs. No fallback to older evidence for a missing line. Preserve original evidence dates across reuse. Compare officer identifiers, DOB, role and name. Evaluate per party and relationship. Invalidate changed decisions at gate and submission.
## Risks / Trade-offs
Legacy packs without proof require fresh work. Missing policy prevents cross-case reuse. Test periods never default into production.

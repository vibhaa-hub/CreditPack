// Declarative, extensible CreditPack workflow topology aligned 1-to-1 with
// cpa_agents/mesh/orchestrator.py and cpa_agents/mesh/agents.py.
// To add, rename, or reorder any orchestrator step, agent, tool group, or human gate,
// edit this file — the layout, connectors, and live state engine adapt automatically.

export type NodeKind = "orchestrator" | "agent" | "human";

export type IconKey =
  | "orchestrator"
  | "case_open"
  | "intake"
  | "entity"
  | "documents"
  | "screening"
  | "dd_summary"
  | "bureau"
  | "merge"
  | "request"
  | "financial"
  | "narrative"
  | "gate"
  | "discrepancy"
  | "disposition"
  | "manual_checks"
  | "review"
  | "pricing"
  | "authorise"
  | "submit"
  | "credit"
  | "handoffs"
  | "conditions"
  | "closure";

export type ToolGroupDef = {
  id: string;
  label: string;
  tools: string[];
};

export type WorkflowStageDef = {
  id: string;
  title: string;
  order: number;
};

export type WorkflowNodeDef = {
  id: string;
  stageId: string;
  kind: NodeKind;
  title: string;
  subtitle: string;
  roleHint?: string;
  icon: IconKey;
  /** Backend agent name(s) that execute this node. */
  agents?: string[];
  /** Orchestrator system audit actions associated with this node. */
  systemActions?: string[];
  /** Grouped tool definitions (unknown tools called by an agent are appended dynamically). */
  toolGroups?: ToolGroupDef[];
  /** Target tab in CasePage for one-click navigation from the inspector. */
  tab?: string;
  /** True if conditional per case (hidden in Live Execution when not applicable). */
  conditional?: boolean;
};

export type WorkflowEdgeDef = {
  from: string;
  to: string;
};

export const WORKFLOW_STAGES: WorkflowStageDef[] = [
  { id: "open", title: "1. Opened", order: 0 },
  { id: "intake", title: "2. Intake", order: 1 },
  { id: "gather", title: "3. Evidence", order: 2 },
  { id: "screen", title: "4. Screening & Bureau", order: 3 },
  { id: "consolidate", title: "5. Orchestrator Merge", order: 4 },
  { id: "analysis", title: "6. Request & Analysis", order: 5 },
  { id: "narrative", title: "7. Drafting", order: 6 },
  { id: "validation", title: "8. Readiness Gate", order: 7 },
  { id: "human_reviews", title: "9. Human Gates", order: 8 },
  { id: "submission", title: "10. Submission", order: 9 },
  { id: "credit_decision", title: "11. Decision", order: 10 },
  { id: "post_approval", title: "12. Post-Approval", order: 11 },
];

export const WORKFLOW_NODES: WorkflowNodeDef[] = [
  // Stage 1: Case Opened (Orchestrator capture_request)
  {
    id: "orchestrator_capture",
    stageId: "open",
    kind: "orchestrator",
    title: "Case Opened & Captured",
    subtitle: "Orchestrator captures request & documents",
    roleHint: "Orchestrator",
    icon: "case_open",
    systemActions: ["request_captured", "run_started"],
    tab: "documents",
  },

  // Stage 2: Intake & Similar Cases
  {
    id: "intake_classifier_agent",
    stageId: "intake",
    kind: "agent",
    title: "Intake & Similar Cases",
    subtitle: "Registers case, checklist & checks related cases",
    roleHint: "Intake Agent",
    icon: "intake",
    agents: ["intake_classifier_agent"],
    tab: "gate",
    toolGroups: [
      { id: "register_case", label: "Register case", tools: ["register_case"] },
      { id: "related_cases", label: "Similar / related cases", tools: ["find_related_cases"] },
      { id: "checklist", label: "Requirement checklist", tools: ["get_requirement_checklist"] },
    ],
  },

  // Stage 3: Parallel Evidence (Branch A: Entity & Ownership | Branch B: Document Reading)
  {
    id: "entity_structure_agent",
    stageId: "gather",
    kind: "agent",
    title: "Entity & Ownership",
    subtitle: "Parties & Companies House verification",
    roleHint: "Entity Agent",
    icon: "entity",
    agents: ["entity_structure_agent"],
    tab: "evidence",
    toolGroups: [
      { id: "parties", label: "Record parties", tools: ["record_party"] },
      { id: "ch_lookup", label: "Companies House", tools: ["companies_house_lookup"] },
      { id: "ch_compare", label: "Compare registry", tools: ["compare_with_registry"] },
      { id: "verify", label: "Record verification", tools: ["record_verification"] },
    ],
  },
  {
    id: "document_ingestion_agent",
    stageId: "gather",
    kind: "agent",
    title: "Document Reading",
    subtitle: "Reads files, tables & extracts accounts",
    roleHint: "Document Agent",
    icon: "documents",
    agents: ["document_ingestion_agent"],
    tab: "documents",
    toolGroups: [
      { id: "list_docs", label: "List documents", tools: ["list_case_documents"] },
      { id: "read_docs", label: "Inspect & read files", tools: ["document_outline", "read_document", "read_pages", "read_table", "find_in_document", "verify_total"] },
      { id: "info_items", label: "Capture info", tools: ["record_info_item", "record_note"] },
      { id: "financials", label: "Extract financials", tools: ["record_financial_statement", "record_statement_from_cells", "import_ixbrl_accounts"] },
    ],
  },

  // Stage 4: Screening & Bureau (Branch A: DD Screening + Summary | Branch B: Bureau & Credit Ref)
  {
    id: "due_diligence_screening",
    stageId: "screen",
    kind: "agent",
    title: "Due Diligence Screening",
    subtitle: "Sanctions, Identity, Adverse Media & DD Summary",
    roleHint: "DD Agents + Orchestrator",
    icon: "screening",
    agents: ["dd_sanctions_agent", "dd_identity_agent", "dd_adverse_media_agent", "dd_summary_agent"],
    systemActions: ["merge_due_diligence"],
    tab: "checks",
    toolGroups: [
      { id: "sanctions", label: "UK Sanctions", tools: ["sanctions_screen"] },
      { id: "adverse_media", label: "Adverse media", tools: ["adverse_media_search"] },
      { id: "record_chk", label: "Record checks", tools: ["record_check_result"] },
      { id: "route_hit", label: "Route hits", tools: ["request_hit_disposition"] },
      { id: "check_reg", label: "Check register", tools: ["check_register"] },
    ],
  },
  {
    id: "bureau_external_agent",
    stageId: "screen",
    kind: "agent",
    title: "Bureau & Credit Ref",
    subtitle: "Credit reference, held records & freshness",
    roleHint: "Bureau Agent",
    icon: "bureau",
    agents: ["bureau_external_agent"],
    tab: "evidence",
    toolGroups: [
      { id: "credit_ref", label: "Credit reference", tools: ["credit_reference_lookup"] },
      { id: "held_data", label: "Held records", tools: ["lookup_held_data"] },
      { id: "staleness", label: "Freshness check", tools: ["assess_staleness"] },
    ],
  },

  // Stage 5: Orchestrator Merge & Gap Consolidation
  {
    id: "orchestrator_merge_gaps",
    stageId: "consolidate",
    kind: "orchestrator",
    title: "Orchestrator · Merge & Gaps",
    subtitle: "Merges parallel evidence & consolidates gaps",
    roleHint: "Orchestrator",
    icon: "orchestrator",
    agents: ["gap_consolidator_agent"],
    systemActions: ["merge_evidence"],
    tab: "gate",
    toolGroups: [
      { id: "info_gaps", label: "Check info gaps", tools: ["list_info_gaps"] },
      { id: "info_req", label: "Request info", tools: ["record_info_request"] },
    ],
  },

  // Stage 6: Request & Financial Analysis
  {
    id: "pack_request_agent",
    stageId: "analysis",
    kind: "agent",
    title: "Lending Request",
    subtitle: "Captures facility & pricing request",
    roleHint: "Request Agent",
    icon: "request",
    agents: ["pack_request_agent"],
    tab: "request",
    toolGroups: [
      { id: "lending_req", label: "Lending request", tools: ["record_lending_request"] },
      { id: "pricing_req", label: "Request pricing", tools: ["request_pricing_authorisation"] },
    ],
  },
  {
    id: "financial_analysis_agent",
    stageId: "analysis",
    kind: "agent",
    title: "Financial Analysis",
    subtitle: "Facilities, security, ratios & reconciliation",
    roleHint: "Financial Agent",
    icon: "financial",
    agents: ["financial_analysis_agent"],
    tab: "analysis",
    toolGroups: [
      { id: "facilities", label: "Facilities & security", tools: ["record_facility", "record_security"] },
      { id: "measures", label: "Calculate measures", tools: ["calculate_measures"] },
      { id: "reconcile", label: "Reconcile figures", tools: ["reconcile_financials", "financial_quality_flags"] },
    ],
  },

  // Stage 7: Narrative Drafting & Critic
  {
    id: "narrative_drafting",
    stageId: "narrative",
    kind: "agent",
    title: "Narrative Drafting & Critic",
    subtitle: "Drafts 4 sections, merges & reviews compliance",
    roleHint: "Drafting Agents + Orchestrator",
    icon: "narrative",
    agents: [
      "nd_business_background_agent",
      "nd_management_assessment_agent",
      "nd_conduct_performance_agent",
      "nd_security_esg_agent",
      "nd_critic_agent",
    ],
    systemActions: ["merge_drafts"],
    tab: "narrative",
    toolGroups: [
      { id: "draft_sec", label: "Draft sections", tools: ["save_template_section"] },
      { id: "review_sec", label: "Critic review", tools: ["review_drafts"] },
    ],
  },

  // Stage 8: Readiness Gate & Orchestrator Handoff to Humans
  {
    id: "pack_validation_agent",
    stageId: "validation",
    kind: "orchestrator",
    title: "Readiness Gate",
    subtitle: "Validates pack & pauses for human gates",
    roleHint: "Validation + Orchestrator",
    icon: "gate",
    agents: ["pack_validation_agent"],
    systemActions: ["awaiting_humans"],
    tab: "gate",
    toolGroups: [
      { id: "gate", label: "Readiness check", tools: ["run_completeness_gate"] },
      { id: "sub_req", label: "Request authorisation", tools: ["request_submission_authorisation"] },
    ],
  },

  // Stage 9: Individual Human Reviews & Approvals
  {
    id: "human_discrepancy",
    stageId: "human_reviews",
    kind: "human",
    title: "Discrepancy Resolution",
    subtitle: "Resolve Companies House mismatches",
    roleHint: "Onboarding Analyst",
    icon: "discrepancy",
    tab: "evidence",
    conditional: true,
  },
  {
    id: "human_screening",
    stageId: "human_reviews",
    kind: "human",
    title: "Screening Disposition",
    subtitle: "Review sanctions / adverse media hits",
    roleHint: "Financial Crime Analyst",
    icon: "disposition",
    tab: "checks",
    conditional: true,
  },
  {
    id: "human_manual_checks",
    stageId: "human_reviews",
    kind: "human",
    title: "Manual KYC / AML / IDV",
    subtitle: "Complete manual party checks",
    roleHint: "Onboarding / FinCrime",
    icon: "manual_checks",
    tab: "checks",
    conditional: true,
  },
  {
    id: "human_narrative",
    stageId: "human_reviews",
    kind: "human",
    title: "Narrative Review",
    subtitle: "Accept drafted pack sections",
    roleHint: "Case Owner",
    icon: "review",
    tab: "narrative",
    conditional: true,
  },
  {
    id: "human_pricing",
    stageId: "human_reviews",
    kind: "human",
    title: "Pricing Approval",
    subtitle: "Authorise pricing & terms",
    roleHint: "Pricing Authority",
    icon: "pricing",
    tab: "request",
  },
  {
    id: "human_submission_auth",
    stageId: "human_reviews",
    kind: "human",
    title: "Submission Authorisation",
    subtitle: "Approve pack for Credit",
    roleHint: "Case Owner",
    icon: "authorise",
    tab: "submission",
  },

  // Stage 10: Orchestrator Submission Gate & Pack Transmit
  {
    id: "pack_transmit_agent",
    stageId: "submission",
    kind: "orchestrator",
    title: "Submission Gate & Send",
    subtitle: "Orchestrator gate check & pack transmission",
    roleHint: "Orchestrator + Transmit Agent",
    icon: "submit",
    agents: ["pack_transmit_agent"],
    systemActions: ["submission_gate", "submission_blocked"],
    tab: "submission",
    toolGroups: [
      { id: "transmit", label: "Transmit pack", tools: ["transmit_pack"] },
      { id: "queries", label: "Credit queries", tools: ["list_credit_queries"] },
    ],
  },

  // Stage 11: Credit Decision
  {
    id: "human_credit_decision",
    stageId: "credit_decision",
    kind: "human",
    title: "Credit Decision",
    subtitle: "Approve, approve with conditions, or decline",
    roleHint: "Credit Underwriter",
    icon: "credit",
    tab: "credit",
  },

  // Stage 12: Post-Approval Activities
  {
    id: "post_handoffs",
    stageId: "post_approval",
    kind: "agent",
    title: "Post-Approval Handoffs",
    subtitle: "Initiate & complete operations handoffs",
    roleHint: "Post-Approval Agent · Ops",
    icon: "handoffs",
    agents: ["post_approval_agent"],
    tab: "handoffs",
    conditional: true,
    toolGroups: [
      { id: "init_handoffs", label: "Start handoffs", tools: ["initiate_handoffs"] },
    ],
  },
  {
    id: "post_conditions",
    stageId: "post_approval",
    kind: "human",
    title: "Conditions of Approval",
    subtitle: "Satisfy credit conditions",
    roleHint: "Case Owner / Ops",
    icon: "conditions",
    tab: "handoffs",
    conditional: true,
  },
  {
    id: "post_closure",
    stageId: "post_approval",
    kind: "orchestrator",
    title: "Case Closure",
    subtitle: "Closure check & next review date",
    roleHint: "Post-Approval · Ops",
    icon: "closure",
    agents: ["post_approval_agent"],
    tab: "handoffs",
    conditional: true,
    toolGroups: [
      { id: "closure", label: "Closure check", tools: ["check_case_closure"] },
      { id: "review_date", label: "Next review date", tools: ["next_review_date"] },
    ],
  },
];

export const WORKFLOW_EDGES: WorkflowEdgeDef[] = [
  // Open -> Intake
  { from: "orchestrator_capture", to: "intake_classifier_agent" },

  // Intake -> Parallel Branches (Entity & Ownership || Document Reading)
  { from: "intake_classifier_agent", to: "entity_structure_agent" },
  { from: "intake_classifier_agent", to: "document_ingestion_agent" },

  // Branch A: Entity -> Due Diligence Screening | Branch B: Documents -> Bureau
  { from: "entity_structure_agent", to: "due_diligence_screening" },
  { from: "document_ingestion_agent", to: "bureau_external_agent" },

  // Join at Orchestrator Merge & Gaps
  { from: "due_diligence_screening", to: "orchestrator_merge_gaps" },
  { from: "bureau_external_agent", to: "orchestrator_merge_gaps" },

  // Orchestrator Merge -> Request & Financial Analysis
  { from: "orchestrator_merge_gaps", to: "pack_request_agent" },
  { from: "orchestrator_merge_gaps", to: "financial_analysis_agent" },

  // Request & Financial Analysis -> Narrative Drafting
  { from: "pack_request_agent", to: "narrative_drafting" },
  { from: "financial_analysis_agent", to: "narrative_drafting" },

  // Narrative Drafting -> Readiness Gate
  { from: "narrative_drafting", to: "pack_validation_agent" },

  // Readiness Gate -> Human Reviews & Approvals
  { from: "pack_validation_agent", to: "human_discrepancy" },
  { from: "pack_validation_agent", to: "human_screening" },
  { from: "pack_validation_agent", to: "human_manual_checks" },
  { from: "pack_validation_agent", to: "human_narrative" },
  { from: "pack_validation_agent", to: "human_pricing" },
  { from: "pack_validation_agent", to: "human_submission_auth" },

  // Human Reviews -> Submission Gate & Transmit
  { from: "human_discrepancy", to: "pack_transmit_agent" },
  { from: "human_screening", to: "pack_transmit_agent" },
  { from: "human_manual_checks", to: "pack_transmit_agent" },
  { from: "human_narrative", to: "pack_transmit_agent" },
  { from: "human_pricing", to: "pack_transmit_agent" },
  { from: "human_submission_auth", to: "pack_transmit_agent" },

  // Submission -> Credit Decision
  { from: "pack_transmit_agent", to: "human_credit_decision" },

  // Credit Decision -> Post-Approval
  { from: "human_credit_decision", to: "post_handoffs" },
  { from: "human_credit_decision", to: "post_conditions" },
  { from: "human_credit_decision", to: "post_closure" },
];

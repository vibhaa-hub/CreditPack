import { useNavigate, useParams } from "react-router-dom";
import { Alert, Badge, Box, Button, Card, CardContent, Chip, CircularProgress, LinearProgress, Stack, Step, StepLabel, Stepper,
  Tab, Tabs, Typography } from "@mui/material";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import SendIcon from "@mui/icons-material/Send";
import { useCase, useCaseStream, useRun } from "../hooks";
import { GateChip, RunChip, StatusChip } from "../components/bits";
import { AnalysisTab, AuditTab, ChecksTab, CreditTab, DocumentsTab, EvidenceTab, GateTab, HandoffsTab, NarrativeTab, RequestTab,
  SubmissionTab, TAB_LABELS } from "../components/tabs";
import { label, type CaseDetail } from "../api";
import { agentName, plain } from "../words";

const TABS = ["gate", "documents", "evidence", "checks", "analysis", "narrative", "request", "submission", "credit", "handoffs", "audit"] as const;

// what the agents do during preparation, and which agents finish each part
const STAGES: [string, string[]][] = [
  ["Intake", ["intake_classifier_agent"]],
  ["Evidence", ["entity_structure_agent", "document_ingestion_agent", "bureau_external_agent", "dd_summary_agent"]],
  ["Gaps", ["gap_consolidator_agent"]],
  ["Request", ["pack_request_agent"]],
  ["Analysis", ["financial_analysis_agent"]],
  ["Drafting", ["nd_critic_agent"]],
  ["Validation", ["pack_validation_agent"]],
];

/** The case's whole life, start to finish; each step is done only when the record says so. */
function lifecycle(d: CaseDetail): { steps: string[]; active: number; failed: number | null } {
  const st = d.state;
  const approved = ["approved", "approved with conditions"].includes(st.credit_outcome);
  const handoffs: { status: string }[] = st.handoffs ?? [];
  const done = [
    true,
    !!st.gate_status,
    !!d.gate?.submission_may_be_authorised || !!st.submission_authorised_by || !!st.submitted,
    !!st.submission_authorised_by || !!st.submitted,
    !!st.submitted,
    !!st.credit_outcome,
    approved && handoffs.length > 0 && handoffs.every((h) => ["complete", "closed"].includes(h.status)),
  ];
  const steps = ["Opened", "Prepared by agents", "Reviews and checks", "Authorised", "Sent to Credit", "Credit decision", "Post-approval"];
  const active = done.indexOf(false);
  return { steps, active: active < 0 ? steps.length : active, failed: st.credit_outcome === "declined" ? 5 : null };
}

export default function CasePage() {
  const { sid = "", tab = "gate" } = useParams();
  const nav = useNavigate();
  useCaseStream(sid);
  const q = useCase(sid);
  const run = useRun(sid);
  if (q.isLoading) return <Box sx={{ display: "grid", placeItems: "center", py: 10 }}><CircularProgress /></Box>;
  if (q.isError || !q.data) return <Alert severity="error">{String(q.error ?? "Case not found")}</Alert>;
  const d = q.data, st = d.state, p = d.permissions, running = d.status.state === "running" || d.status.state === "waiting";
  const done = new Set(d.status.workflow === "preparation" || st.gate_status ? d.status.agents_completed : []);
  const prepRunning = running && d.status.workflow === "preparation";
  const activeStage = STAGES.findIndex(([, agents]) => !agents.every((a) => done.has(a)));
  const current = TABS.includes(tab as (typeof TABS)[number]) ? tab : "gate";
  const life = lifecycle(d);
  const waitingOn = (t: string) => d.waiting.filter((w) => w.tab === t).length;

  return (
    <Stack spacing={2}>
      <Card>
        {running && <LinearProgress />}
        <CardContent>
          <Stack direction={{ xs: "column", md: "row" }} spacing={2} justifyContent="space-between" alignItems={{ md: "flex-start" }}>
            <Box>
              <Typography variant="h5">{st.case_id ?? "New case"} <Typography component="span" color="text.secondary" variant="h6">{st.dealer_name ? `· ${st.dealer_name}` : ""}</Typography></Typography>
              <Stack direction="row" spacing={1} sx={{ mt: 1 }} flexWrap="wrap" useFlexGap alignItems="center">
                <Typography variant="body2" color="text.secondary">Owner <b>{d.owner}</b></Typography>
                {(st.case_types ?? []).map((t: string) => <Chip key={t} size="small" label={label(t)} />)}
                <GateChip gate={st.gate_status} />
                <RunChip state={d.status.state} />
                {st.submitted && <StatusChip tone="info" label={`Sent to Credit · pack version ${st.submitted.pack_version}`} />}
                {st.credit_outcome && <StatusChip tone={st.credit_outcome === "declined" ? "error" : "success"} label={label(st.credit_outcome)} />}
              </Stack>
            </Box>
            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
              {p.run_preparation?.allowed && !st.submitted && (
                <Button variant="outlined" startIcon={<PlayArrowIcon />} disabled={running || run.isPending}
                  onClick={() => run.mutate("preparation")}>{st.gate_status ? "Run preparation again" : "Run preparation"}</Button>)}
              {p.run_submission?.allowed && st.submission_authorised_by && !st.submitted && (
                <Button variant="contained" startIcon={<SendIcon />} disabled={running || run.isPending}
                  onClick={() => run.mutate("submission")}>Send to Credit</Button>)}
              {p.run_post_approval?.allowed && ["approved", "approved with conditions"].includes(st.credit_outcome) && !st.handoffs?.length && (
                <Button variant="contained" startIcon={<PlayArrowIcon />} disabled={running || run.isPending}
                  onClick={() => run.mutate("post_approval")}>Start post-approval</Button>)}
            </Stack>
          </Stack>
          <Box sx={{ mt: 2.5, overflowX: "auto" }}>
            <Stepper activeStep={life.active} alternativeLabel>
              {life.steps.map((name, i) => (
                <Step key={name} completed={i < life.active && i !== life.failed}>
                  <StepLabel error={i === life.failed}
                    optional={i === life.failed ? <Typography variant="caption" color="error">Declined</Typography> : undefined}>{name}</StepLabel>
                </Step>))}
            </Stepper>
          </Box>
          {prepRunning && (
            <Box sx={{ mt: 2, p: 1.5, border: 1, borderColor: "divider", borderRadius: 2 }}>
              <Typography variant="caption" color="text.secondary" display="block" sx={{ mb: 1 }}>
                Preparation: step {Math.min((activeStage < 0 ? STAGES.length : activeStage) + 1, STAGES.length)} of {STAGES.length}
                {d.status.agents_completed.length ? ` · last finished: ${agentName(d.status.agents_completed.at(-1)!)}` : ""}
              </Typography>
              <Stepper activeStep={activeStage < 0 ? STAGES.length : activeStage}>
                {STAGES.map(([name]) => <Step key={name}><StepLabel>{name}</StepLabel></Step>)}
              </Stepper>
            </Box>
          )}
          {d.status.error && <Alert severity="error" sx={{ mt: 2 }}>The last run failed: {plain(d.status.error)}</Alert>}
          {d.status.state === "waiting" && <Alert severity="info" sx={{ mt: 2 }}>Waiting for {d.status.waiting_on ? agentName(d.status.waiting_on) : "a worker"}: nothing is running that part yet. The run continues when it starts.</Alert>}
          {d.status.state === "interrupted" && <Alert severity="warning" sx={{ mt: 2 }}>The last run was interrupted. Work up to the last finished step is saved; run it again to continue.</Alert>}
        </CardContent>
        <Tabs value={current} onChange={(_, v) => nav(`/cases/${sid}/${v}`)} variant="scrollable" scrollButtons="auto"
          sx={{ borderTop: 1, borderColor: "divider", px: 1 }}>
          {TABS.map((t) => {
            const n = waitingOn(t);
            return <Tab key={t} value={t} label={n ? (
              <Badge color="warning" badgeContent={n} sx={{ "& .MuiBadge-badge": { right: -10 } }}>
                <Box component="span" sx={{ pr: 0.5 }}>{TAB_LABELS[t]}</Box></Badge>) : TAB_LABELS[t]}
              aria-label={n ? `${TAB_LABELS[t]}, ${n} waiting` : TAB_LABELS[t]} sx={n ? { pr: 3 } : undefined} />;
          })}
        </Tabs>
      </Card>
      <Box>
        {current === "gate" && <GateTab d={d} />}
        {current === "documents" && <DocumentsTab d={d} />}
        {current === "evidence" && <EvidenceTab d={d} />}
        {current === "checks" && <ChecksTab d={d} />}
        {current === "analysis" && <AnalysisTab d={d} />}
        {current === "narrative" && <NarrativeTab d={d} />}
        {current === "request" && <RequestTab d={d} />}
        {current === "submission" && <SubmissionTab d={d} />}
        {current === "credit" && <CreditTab d={d} />}
        {current === "handoffs" && <HandoffsTab d={d} />}
        {current === "audit" && <AuditTab d={d} />}
      </Box>
    </Stack>
  );
}


import { useNavigate, useParams } from "react-router-dom";
import { Alert, Badge, Box, Button, Card, CardContent, CircularProgress, LinearProgress, Stack, Step, StepLabel, Stepper,
  Tab, Tabs, Typography } from "@mui/material";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import SendIcon from "@mui/icons-material/Send";
import { useCase, useCaseStream, useRun } from "../hooks";
import { StatusChip, type Tone } from "../components/bits";
import { AnalysisTab, AuditTab, ChecksTab, CreditTab, DocumentsTab, EvidenceTab, GateTab, HandoffsTab, NarrativeTab, RequestTab,
  SubmissionTab, TAB_LABELS } from "../components/tabs";
import { label, type CaseDetail } from "../api";
import { agentName, gapTab, nice, plain } from "../words";

const TABS = ["gate", "documents", "evidence", "checks", "analysis", "narrative", "request", "submission", "credit", "handoffs", "audit"] as const;

function caseStatus(d: CaseDetail): { label: string; tone: Tone } {
  const { state: st, status, gate } = d;
  const active = ["running", "waiting", "queued"].includes(status.state);
  const outcome = st.credit_outcome;
  if (outcome === "declined") return { label: "Declined", tone: "error" };
  if (outcome === "referred") return { label: "Referred", tone: "warning" };
  if (outcome === "approved" || outcome === "approved with conditions") {
    const handoffs: { status: string; reason?: string; approved_terms?: Record<string, unknown> }[] = st.handoffs ?? [];
    if (!handoffs.length) return { label: label(outcome), tone: "info" };

    // Keep the header and last progress step aligned with the post-approval closure checks.
    const conditions: { condition: string; status: string; evidence?: string }[] = st.conditions_status ?? [];
    const satisfied = conditions.length === (st.conditions ?? []).length &&
      (outcome !== "approved with conditions" || conditions.length > 0) &&
      conditions.every((c, i) => c.condition === st.conditions[i] && c.status === "satisfied" && c.evidence?.trim());
    const complete = handoffs.every(h =>
      (h.status === "complete" || (h.status === "closed" && h.reason?.trim())) &&
      Object.keys(st.approved_terms ?? {}).every(k => h.approved_terms?.[k] === st.approved_terms[k]));
    if (complete && satisfied) return { label: "Completed", tone: "success" };
    if (!satisfied) return { label: "Awaiting condition evidence", tone: "warning" };
    return { label: "Post-approval in progress", tone: "info" };
  }
  if (st.submitted) {
    if (d.queries.some(q => q.status !== "resolved")) return { label: "Credit query open", tone: "warning" };
    return { label: "Sent to Credit", tone: "info" };
  }
  if (active) return { label: status.workflow === "submission" ? "Sending to Credit" : "Preparing", tone: "info" };
  if (["failed", "interrupted"].includes(status.state)) return { label: "Needs attention", tone: "warning" };
  if (gate?.submission_may_be_authorised ?? ["PASS", "ADVISORY"].includes(st.gate_status)) {
    return { label: st.submission_authorised_by ? "Ready to send" : "Ready for authorisation", tone: "info" };
  }
  if (st.gate_status || d.waiting.length || gate?.gaps.length) return { label: "Awaiting human action", tone: "warning" };
  return { label: "New", tone: "default" };
}

/** The case's whole life, start to finish; each step is done only when the record says so. */
function lifecycle(d: CaseDetail, completed: boolean): { steps: string[]; active: number; failed: number | null } {
  const st = d.state;
  const done = [
    true,
    !!st.gate_status,
    !!d.gate?.submission_may_be_authorised || !!st.submission_authorised_by || !!st.submitted,
    !!st.submission_authorised_by || !!st.submitted,
    !!st.submitted,
    !!st.credit_outcome,
    completed,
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
  const current = TABS.includes(tab as (typeof TABS)[number]) ? tab : "gate";
  const badge = caseStatus(d);
  const life = lifecycle(d, badge.label === "Completed");
  const waitingOn = (t: string) => {
    const waitingCount = d.waiting.filter((w) => w.tab === t).length;
    if (st.submitted || !d.gate?.gaps?.length) return waitingCount;
    const gapCount = d.gate.gaps.filter((g) => gapTab(g) === t).length;
    return Math.max(waitingCount, gapCount);
  };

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
                {!!st.case_types?.length && <Typography variant="body2" color="text.secondary">
                  {st.case_types.map((t: string) => label(t)).join(", ")}
                </Typography>}
                <Box role="status"><StatusChip {...badge} /></Box>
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
            <Typography variant="caption" color="text.secondary">
              Automation: {nice(d.status.state)}
              {st.submitted?.pack_version && <> · Sent to Credit with pack version {st.submitted.pack_version}</>}
            </Typography>
          </Box>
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


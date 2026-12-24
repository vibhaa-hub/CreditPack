import { useNavigate, useParams } from "react-router-dom";
import { Alert, Box, Button, Card, CardContent, CircularProgress, LinearProgress, Stack, Step, StepLabel, Stepper,
  Tab, Tabs, Typography, useTheme } from "@mui/material";
import CheckCircleOutlineIcon from "@mui/icons-material/CheckCircleOutline";
import ErrorOutlineIcon from "@mui/icons-material/ErrorOutline";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import RadioButtonUncheckedIcon from "@mui/icons-material/RadioButtonUnchecked";
import SendIcon from "@mui/icons-material/Send";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import { useCase, useCaseStream, useRun } from "../hooks";
import type { Tone } from "../components/bits";
import { AnalysisTab, AuditTab, ChecksTab, CreditTab, DocumentsTab, EvidenceTab, GateTab, HandoffsTab, NarrativeTab, RequestTab,
  SubmissionTab, TAB_LABELS } from "../components/tabs";
import { label, type CaseDetail } from "../api";
import { agentName, gapTab, plain } from "../words";

const TABS = ["gate", "documents", "evidence", "checks", "analysis", "narrative", "request", "submission", "credit", "handoffs", "audit"] as const;

function StatusPill({ tone, label: text, dark }: { tone: Tone; label: string; dark: boolean }) {
  const palette: Record<Tone, { bg: string; border: string; color: string }> = dark
    ? {
      warning: { bg: "rgba(240, 185, 90, 0.14)", border: "rgba(240, 185, 90, 0.34)", color: "#F2BE63" },
      success: { bg: "rgba(47, 163, 118, 0.16)", border: "rgba(47, 163, 118, 0.36)", color: "#5CD19C" },
      error: { bg: "rgba(242, 125, 114, 0.15)", border: "rgba(242, 125, 114, 0.36)", color: "#F4877C" },
      info: { bg: "rgba(95, 194, 214, 0.14)", border: "rgba(95, 194, 214, 0.32)", color: "#6CD0E4" },
      default: { bg: "#242826", border: "rgba(255, 255, 255, 0.14)", color: "#B8BEB9" },
    }
    : {
      warning: { bg: "#FEF5E6", border: "#F2D7A8", color: "#9A5B00" },
      success: { bg: "#EBF7F0", border: "#BCE3CE", color: "#146C43" },
      error: { bg: "#FEF0EE", border: "#F5C6C1", color: "#B42318" },
      info: { bg: "#EDF6F8", border: "#C3DFE6", color: "#1B5E6E" },
      default: { bg: "#F4F2EC", border: "#DDD9CE", color: "#4F534E" },
    };
  const style = palette[tone];
  const Icon = tone === "success" ? CheckCircleOutlineIcon
    : tone === "warning" ? WarningAmberIcon
      : tone === "error" ? ErrorOutlineIcon
        : tone === "info" ? InfoOutlinedIcon
          : RadioButtonUncheckedIcon;
  return (
    <Box
      role="status"
      sx={{
        display: "inline-flex",
        alignItems: "center",
        gap: 0.65,
        px: 1.25,
        py: 0.35,
        borderRadius: "999px",
        border: "1px solid",
        borderColor: style.border,
        bgcolor: style.bg,
        color: style.color,
        fontSize: 12.5,
        fontWeight: 650,
        lineHeight: 1.35,
      }}
    >
      <Icon sx={{ fontSize: 15 }} />
      <span>{text}</span>
    </Box>
  );
}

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
  const theme = useTheme();
  const dark = theme.palette.mode === "dark";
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
    <Stack spacing={2.5}>
      <Card
        sx={{
          borderRadius: "12px",
          overflow: "hidden",
          bgcolor: dark ? "#1B1E1C" : "#FFFFFF",
          backgroundImage: "none",
          borderColor: dark ? "rgba(255,255,255,0.09)" : "#DFDCD3",
          boxShadow: dark ? "none" : "0 2px 10px rgba(24, 24, 20, 0.04)",
        }}
      >
        {running && (
          <LinearProgress
            sx={{
              height: 3,
              bgcolor: dark ? "rgba(47, 163, 118, 0.18)" : "#E2EFE8",
              "& .MuiLinearProgress-bar": { bgcolor: dark ? "#2FA376" : "#134E3A" },
            }}
          />
        )}
        <CardContent sx={{ px: { xs: 2, sm: 3 }, pt: { xs: 2, sm: 2.75 }, pb: { xs: 2, sm: 2.5 } }}>
          <Stack direction={{ xs: "column", md: "row" }} spacing={2} justifyContent="space-between" alignItems={{ md: "flex-start" }}>
            <Box sx={{ minWidth: 0 }}>
              <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap alignItems="center">
                <Box
                  component="span"
                  sx={{
                    px: 1.25,
                    py: 0.35,
                    borderRadius: "999px",
                    border: "1px solid",
                    borderColor: dark ? "rgba(255,255,255,0.12)" : "#DDD9CE",
                    bgcolor: dark ? "#242826" : "#F4F2EC",
                    color: dark ? "#E8E7E1" : "#262925",
                    fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
                    fontSize: 12.5,
                    fontWeight: 600,
                    lineHeight: 1.35,
                    letterSpacing: "0.01em",
                  }}
                >
                  {st.case_id ?? "New case"}
                </Box>
                {!!st.case_types?.length && st.case_types.map((t: string) => (
                  <Box
                    key={t}
                    component="span"
                    sx={{
                      px: 1.25,
                      py: 0.35,
                      borderRadius: "999px",
                      border: "1px solid",
                      borderColor: dark ? "rgba(255,255,255,0.12)" : "#DDD9CE",
                      bgcolor: "transparent",
                      color: dark ? "#C8CDC9" : "#4A4F4A",
                      fontSize: 12.5,
                      fontWeight: 500,
                      lineHeight: 1.35,
                    }}
                  >
                    {label(t)}
                  </Box>
                ))}
                <StatusPill tone={badge.tone} label={badge.label} dark={dark} />
              </Stack>

              <Typography
                component="h1"
                variant="h5"
                sx={{
                  mt: 1.15,
                  fontSize: { xs: 21, sm: 24 },
                  fontWeight: 700,
                  letterSpacing: "-0.02em",
                  lineHeight: 1.25,
                  color: dark ? "#F2F1EC" : "#181A17",
                }}
              >
                {st.dealer_name || st.case_id || "New case"}
              </Typography>

              <Stack direction="row" spacing={1.25} sx={{ mt: 0.75 }} flexWrap="wrap" useFlexGap alignItems="center">
                <Typography variant="body2" sx={{ color: dark ? "#979D98" : "#626761", fontSize: 13.5 }}>
                  Owner{" "}
                  <Box component="span" sx={{ fontWeight: 650, color: dark ? "#EAE9E3" : "#1F221F" }}>
                    {d.owner}
                  </Box>
                </Typography>
                {st.submitted?.pack_version && (
                  <Typography variant="body2" sx={{ color: dark ? "#979D98" : "#626761", fontSize: 13.5 }}>
                    · Sent to Credit with pack version{" "}
                    <Box component="span" sx={{ fontWeight: 650, color: dark ? "#EAE9E3" : "#1F221F" }}>
                      {st.submitted.pack_version}
                    </Box>
                  </Typography>
                )}
              </Stack>
            </Box>

            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap sx={{ pt: { md: 1.25 }, flexShrink: 0 }}>
              {p.run_preparation?.allowed && !st.submitted && (
                <Button
                  variant="outlined"
                  startIcon={<PlayArrowIcon />}
                  disabled={running || run.isPending}
                  onClick={() => run.mutate("preparation")}
                  sx={{
                    borderRadius: "8px",
                    px: 1.75,
                    py: 0.75,
                    fontSize: 13.5,
                    fontWeight: 600,
                    bgcolor: dark ? "#222624" : "#FFFFFF",
                    borderColor: dark ? "rgba(255,255,255,0.16)" : "#CFCBC0",
                    color: dark ? "#F2F1EC" : "#1F221F",
                    "&:hover": {
                      bgcolor: dark ? "#2A2F2C" : "#F6F5F0",
                      borderColor: dark ? "rgba(255,255,255,0.26)" : "#B5B0A4",
                    },
                  }}
                >
                  {st.gate_status ? "Run preparation again" : "Run preparation"}
                </Button>
              )}
              {p.run_submission?.allowed && st.submission_authorised_by && !st.submitted && (
                <Button
                  variant="contained"
                  startIcon={<SendIcon />}
                  disabled={running || run.isPending}
                  onClick={() => run.mutate("submission")}
                  sx={{
                    borderRadius: "8px",
                    px: 2,
                    py: 0.75,
                    fontSize: 13.5,
                    fontWeight: 600,
                    bgcolor: dark ? "#1E7A56" : "#134E3A",
                    color: "#FFFFFF",
                    "&:hover": { bgcolor: dark ? "#258F66" : "#0E3D2D" },
                  }}
                >
                  Send to Credit
                </Button>
              )}
              {p.run_post_approval?.allowed && ["approved", "approved with conditions"].includes(st.credit_outcome) && !st.handoffs?.length && (
                <Button
                  variant="contained"
                  startIcon={<PlayArrowIcon />}
                  disabled={running || run.isPending}
                  onClick={() => run.mutate("post_approval")}
                  sx={{
                    borderRadius: "8px",
                    px: 2,
                    py: 0.75,
                    fontSize: 13.5,
                    fontWeight: 600,
                    bgcolor: dark ? "#1E7A56" : "#134E3A",
                    color: "#FFFFFF",
                    "&:hover": { bgcolor: dark ? "#258F66" : "#0E3D2D" },
                  }}
                >
                  Start post-approval
                </Button>
              )}
            </Stack>
          </Stack>

          <Box
            sx={{
              mt: 2.5,
              px: { xs: 1.25, sm: 2.5 },
              py: { xs: 1.75, sm: 2.25 },
              borderRadius: "10px",
              bgcolor: dark ? "#141716" : "#F8F7F3",
              border: "1px solid",
              borderColor: dark ? "rgba(255,255,255,0.07)" : "#E8E5DD",
              overflowX: "auto",
            }}
          >
            <Stepper
              activeStep={life.active}
              alternativeLabel
              sx={{
                minWidth: 640,
                "& .MuiStepConnector-root": {
                  top: 15,
                  left: "calc(-50% + 18px)",
                  right: "calc(50% + 18px)",
                },
                "& .MuiStepConnector-line": {
                  borderTopWidth: 2,
                  borderColor: dark ? "rgba(255,255,255,0.12)" : "#DCD8CE",
                },
                "& .MuiStepConnector-root.Mui-completed .MuiStepConnector-line, & .MuiStepConnector-root.Mui-active .MuiStepConnector-line": {
                  borderColor: dark ? "#2FA376" : "#146C43",
                },
                "& .MuiStepIcon-root": {
                  width: 30,
                  height: 30,
                  fontSize: 30,
                  color: "transparent",
                  border: "1.5px solid",
                  borderColor: dark ? "rgba(255,255,255,0.18)" : "#CFCBC0",
                  borderRadius: "50%",
                  "& .MuiStepIcon-text": {
                    fill: dark ? "#979D98" : "#6A6F69",
                    fontWeight: 600,
                    fontSize: "0.75rem",
                  },
                  "&.Mui-completed": {
                    border: "none",
                    color: dark ? "#2FA376" : "#146C43",
                    transform: "scale(1.15)",
                  },
                  "&.Mui-active": {
                    border: "none",
                    color: dark ? "#2FA376" : "#134E3A",
                    boxShadow: dark ? "0 0 0 5px rgba(47, 163, 118, 0.22)" : "0 0 0 5px rgba(19, 78, 58, 0.14)",
                    "& .MuiStepIcon-text": {
                      fill: dark ? "#0D1A14" : "#FFFFFF",
                      fontWeight: 700,
                    },
                  },
                  "&.Mui-error": {
                    border: "none",
                    borderRadius: 0,
                    color: dark ? "#E56358" : "#B42318",
                  },
                },
                "& .MuiStepLabel-label": {
                  mt: "10px !important",
                  fontSize: 12.5,
                  fontWeight: 500,
                  color: dark ? "#8A908B" : "#6D716B",
                  "&.Mui-completed": {
                    color: dark ? "#C8CDC9" : "#3E433E",
                    fontWeight: 500,
                  },
                  "&.Mui-active": {
                    color: dark ? "#F2F1EC" : "#181A17",
                    fontWeight: 700,
                  },
                  "&.Mui-error": {
                    color: dark ? "#F4877C" : "#B42318",
                    fontWeight: 650,
                  },
                },
              }}
            >
              {life.steps.map((name, i) => (
                <Step key={name} completed={i < life.active && i !== life.failed}>
                  <StepLabel
                    error={i === life.failed}
                    optional={i === life.failed ? <Typography variant="caption" color="error">Declined</Typography> : undefined}
                  >
                    {name}
                  </StepLabel>
                </Step>
              ))}
            </Stepper>
          </Box>

          {d.status.error && <Alert severity="error" sx={{ mt: 2, borderRadius: "8px" }}>The last run failed: {plain(d.status.error)}</Alert>}
          {d.status.state === "waiting" && <Alert severity="info" sx={{ mt: 2, borderRadius: "8px" }}>Waiting for {d.status.waiting_on ? agentName(d.status.waiting_on) : "a worker"}: nothing is running that part yet. The run continues when it starts.</Alert>}
          {d.status.state === "interrupted" && <Alert severity="warning" sx={{ mt: 2, borderRadius: "8px" }}>The last run was interrupted. Work up to the last finished step is saved; run it again to continue.</Alert>}
        </CardContent>

        <Tabs
          value={current}
          onChange={(_, v) => nav(`/cases/${sid}/${v}`)}
          variant="scrollable"
          scrollButtons="auto"
          TabIndicatorProps={{
            sx: {
              height: 2.5,
              borderRadius: "2px 2px 0 0",
              bgcolor: dark ? "#2FA376" : "#134E3A",
            },
          }}
          sx={{
            borderTop: "1px solid",
            borderColor: dark ? "rgba(255,255,255,0.08)" : "#E8E5DD",
            px: { xs: 1, sm: 2 },
            minHeight: 48,
            "& .MuiTab-root": {
              minHeight: 48,
              px: 1.75,
              fontSize: 13.5,
              fontWeight: 500,
              color: dark ? "#9DA39E" : "#555A54",
              "&:hover": {
                color: dark ? "#EAE9E3" : "#181A17",
              },
              "&.Mui-selected": {
                color: dark ? "#F2F1EC" : "#181A17",
                fontWeight: 650,
              },
            },
          }}
        >
          {TABS.map((t) => {
            const n = waitingOn(t);
            return (
              <Tab
                key={t}
                value={t}
                aria-label={n ? `${TAB_LABELS[t]}, ${n} waiting` : TAB_LABELS[t]}
                label={
                  <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.85 }}>
                    <span>{TAB_LABELS[t]}</span>
                    {n > 0 && (
                      <Box
                        component="span"
                        sx={{
                          minWidth: 20,
                          height: 20,
                          px: 0.7,
                          borderRadius: "999px",
                          display: "inline-flex",
                          alignItems: "center",
                          justifyContent: "center",
                          fontSize: 11.5,
                          fontWeight: 700,
                          lineHeight: 1,
                          bgcolor: dark ? "#F0B44C" : "#FBE7C6",
                          color: dark ? "#1A1408" : "#8A4F00",
                        }}
                      >
                        {n}
                      </Box>
                    )}
                  </Box>
                }
              />
            );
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


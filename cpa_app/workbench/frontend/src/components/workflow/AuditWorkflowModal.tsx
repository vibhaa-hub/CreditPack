import { useCallback, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Box, Button, Chip, Dialog, DialogTitle, Divider, IconButton, Paper, Stack,
  ToggleButton, ToggleButtonGroup, Tooltip, Typography,
} from "@mui/material";
import { alpha, useTheme } from "@mui/material/styles";
import AccountTreeIcon from "@mui/icons-material/AccountTree";
import BuildOutlinedIcon from "@mui/icons-material/BuildOutlined";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import CloseIcon from "@mui/icons-material/Close";
import ErrorIcon from "@mui/icons-material/Error";
import FiberManualRecordIcon from "@mui/icons-material/FiberManualRecord";
import FitScreenIcon from "@mui/icons-material/FitScreen";
import HubIcon from "@mui/icons-material/Hub";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import PersonOutlineIcon from "@mui/icons-material/PersonOutline";
import PlayCircleOutlineIcon from "@mui/icons-material/PlayCircleOutline";
import RadioButtonUncheckedIcon from "@mui/icons-material/RadioButtonUnchecked";
import ScheduleIcon from "@mui/icons-material/Schedule";
import SchemaOutlinedIcon from "@mui/icons-material/SchemaOutlined";
import SmartToyOutlinedIcon from "@mui/icons-material/SmartToyOutlined";
import ZoomInIcon from "@mui/icons-material/ZoomIn";
import ZoomOutIcon from "@mui/icons-material/ZoomOut";
import type { AuditEvent, CaseDetail } from "../../api";
import { TAB_LABELS } from "../tabs";
import WorkflowCanvas from "./WorkflowCanvas";
import { deriveWorkflowState, personName, type NodeStatus } from "./workflowState";

type ViewMode = "live" | "baseline";

type Props = {
  open: boolean;
  onClose: () => void;
  d: CaseDetail;
  events: AuditEvent[];
};

const DEFAULT_ZOOM = 0.85;

const LIVE_LEGEND: { status: NodeStatus; label: string; colorKey: "info" | "success" | "warning" | "error" | "disabled" }[] = [
  { status: "running", label: "Running", colorKey: "info" },
  { status: "completed", label: "Done", colorKey: "success" },
  { status: "waiting", label: "Waiting", colorKey: "warning" },
  { status: "blocked", label: "Blocked", colorKey: "error" },
  { status: "not_started", label: "Pending", colorKey: "disabled" },
];

export default function AuditWorkflowModal({ open, onClose, d, events }: Props) {
  const theme = useTheme();
  const isDark = theme.palette.mode === "dark";
  const nav = useNavigate();
  const [mode, setMode] = useState<ViewMode>("live");
  const [zoom, setZoom] = useState(DEFAULT_ZOOM);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const measuredRef = useRef({ width: 1600, height: 640, viewportWidth: 1200, viewportHeight: 680 });

  const workflow = useMemo(
    () => (open ? deriveWorkflowState(d, events) : null),
    [open, d, events],
  );
  const selected = selectedNodeId && workflow ? workflow.nodesById.get(selectedNodeId) ?? null : null;

  const handleMeasure = useCallback(
    (size: { width: number; height: number; viewportWidth: number; viewportHeight: number }) => {
      measuredRef.current = size;
    },
    [],
  );

  const adjustZoom = (delta: number) => {
    setZoom((z) => Math.max(0.35, Math.min(1.3, Math.round((z + delta) * 100) / 100)));
  };

  const fitToScreen = () => {
    const { width, height, viewportWidth, viewportHeight } = measuredRef.current;
    if (!width || !height || !viewportWidth || !viewportHeight) {
      setZoom(DEFAULT_ZOOM);
      return;
    }
    const fitW = (viewportWidth - 24) / width;
    const fitH = (viewportHeight - 48) / height;
    const target = Math.max(0.38, Math.min(1.0, Math.floor(Math.min(fitW, fitH) * 100) / 100));
    setZoom(target);
  };

  const st = d.state ?? {};
  const pillSurface = theme.palette.background.paper;

  if (!open || !workflow) return null;

  return (
    <Dialog
      open={open}
      onClose={onClose}
      maxWidth={false}
      fullWidth
      PaperProps={{
        sx: {
          width: "96vw",
          height: "92vh",
          maxWidth: 1720,
          borderRadius: 2.5,
          overflow: "hidden",
          display: "flex",
          flexDirection: "column",
        },
      }}
    >
      {/* Ultra-clean Minimal Header */}
      <DialogTitle
        sx={{
          py: 1.25,
          px: 2.5,
          borderBottom: 1,
          borderColor: "divider",
          bgcolor: "background.paper",
        }}
      >
        <Stack direction="row" spacing={1.5} alignItems="center" justifyContent="space-between">
          <Stack direction="row" spacing={1.25} alignItems="center" sx={{ minWidth: 0 }}>
            <Box
              sx={{
                width: 34,
                height: 34,
                borderRadius: 1.5,
                display: "grid",
                placeItems: "center",
                bgcolor: alpha(theme.palette.primary.main, isDark ? 0.22 : 0.10),
                color: "primary.main",
                flexShrink: 0,
              }}
            >
              <AccountTreeIcon fontSize="small" />
            </Box>
            <Box sx={{ minWidth: 0 }}>
              <Stack direction="row" spacing={1} alignItems="center">
                <Typography variant="subtitle1" fontWeight={700} noWrap>
                  {st.case_id ? `${st.case_id}` : "Workflow"}
                  {st.dealer_name ? ` · ${st.dealer_name}` : ""}
                </Typography>
                {workflow.isRunning && (
                  <Chip
                    size="small"
                    color="info"
                    icon={<FiberManualRecordIcon sx={{ fontSize: "9px !important" }} />}
                    label="Live"
                    sx={{ height: 20, fontSize: 11, fontWeight: 600 }}
                  />
                )}
              </Stack>
              <Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>
                {mode === "baseline" ? "Standard reference flow from case opening to closure" : workflow.headline}
              </Typography>
            </Box>
          </Stack>

          <Stack direction="row" spacing={1.25} alignItems="center" flexShrink={0}>
            <ToggleButtonGroup
              size="small"
              exclusive
              value={mode}
              onChange={(_, v: ViewMode | null) => v && setMode(v)}
              aria-label="Workflow mode"
            >
              <ToggleButton value="live" sx={{ px: 1.5, textTransform: "none", fontWeight: 600 }}>
                <PlayCircleOutlineIcon sx={{ fontSize: 17, mr: 0.6 }} />
                Live Execution
              </ToggleButton>
              <ToggleButton value="baseline" sx={{ px: 1.5, textTransform: "none", fontWeight: 600 }}>
                <SchemaOutlinedIcon sx={{ fontSize: 17, mr: 0.6 }} />
                Standard Baseline
              </ToggleButton>
            </ToggleButtonGroup>

            <Tooltip title="Close">
              <IconButton size="small" onClick={onClose} aria-label="Close workflow dialog">
                <CloseIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          </Stack>
        </Stack>
      </DialogTitle>

      {/* Main Canvas Area + Floating Bottom Corner Controls + Slide-over Inspector */}
      <Box sx={{ position: "relative", flex: 1, minHeight: 0, display: "flex", overflow: "hidden" }}>
        <Box sx={{ position: "relative", flex: 1, minWidth: 0, height: "100%", display: "flex" }}>
          <WorkflowCanvas
            workflow={workflow}
            mode={mode}
            zoom={zoom}
            selectedNodeId={selectedNodeId}
            onSelectNode={setSelectedNodeId}
            onMeasureContent={handleMeasure}
          />

          {/* Floating Bottom-Left Pill: Compact Legend / Symbol Key */}
          <Paper
            elevation={3}
            sx={{
              position: "absolute",
              left: 16,
              bottom: 16,
              zIndex: 10,
              px: 1.5,
              py: 0.75,
              borderRadius: 99,
              bgcolor: pillSurface,
              border: 1,
              borderColor: "divider",
              pointerEvents: "auto",
            }}
          >
            {mode === "live" ? (
              <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap" useFlexGap>
                <Stack direction="row" spacing={1.4} alignItems="center">
                  <Stack direction="row" spacing={0.5} alignItems="center">
                    <HubIcon sx={{ fontSize: 14, color: "secondary.main" }} />
                    <Typography variant="caption" color="text.secondary" sx={{ fontSize: 11.2, fontWeight: 500 }}>Orchestrator</Typography>
                  </Stack>
                  <Stack direction="row" spacing={0.5} alignItems="center">
                    <SmartToyOutlinedIcon sx={{ fontSize: 14, color: "primary.main" }} />
                    <Typography variant="caption" color="text.secondary" sx={{ fontSize: 11.2, fontWeight: 500 }}>AI Agent</Typography>
                  </Stack>
                  <Stack direction="row" spacing={0.5} alignItems="center">
                    <PersonOutlineIcon sx={{ fontSize: 14, color: "warning.main" }} />
                    <Typography variant="caption" color="text.secondary" sx={{ fontSize: 11.2, fontWeight: 500 }}>Human Gate</Typography>
                  </Stack>
                </Stack>
                <Divider orientation="vertical" flexItem sx={{ my: 0.2 }} />
                <Stack direction="row" spacing={1.35} alignItems="center">
                  {LIVE_LEGEND.map((item) => (
                    <Stack key={item.status} direction="row" spacing={0.5} alignItems="center">
                      {item.status === "running" ? (
                        <Box
                          component="span"
                          sx={(t) => ({
                            width: 8.5,
                            height: 8.5,
                            borderRadius: "50%",
                            bgcolor: "info.main",
                            boxShadow: `0 0 0 2px ${alpha(t.palette.info.main, 0.25)}`,
                          })}
                        />
                      ) : item.status === "completed" ? (
                        <CheckCircleIcon sx={{ fontSize: 13.5, color: "success.main" }} />
                      ) : item.status === "waiting" ? (
                        <ScheduleIcon sx={{ fontSize: 13.5, color: "warning.main" }} />
                      ) : item.status === "blocked" ? (
                        <ErrorIcon sx={{ fontSize: 13.5, color: "error.main" }} />
                      ) : (
                        <RadioButtonUncheckedIcon sx={{ fontSize: 12.5, color: "text.disabled" }} />
                      )}
                      <Typography variant="caption" color="text.secondary" sx={{ fontSize: 11.2, fontWeight: 500 }}>
                        {item.label}
                      </Typography>
                    </Stack>
                  ))}
                </Stack>
              </Stack>
            ) : (
              <Stack direction="row" spacing={1.75} alignItems="center">
                <Stack direction="row" spacing={0.5} alignItems="center">
                  <HubIcon sx={{ fontSize: 14, color: "secondary.main" }} />
                  <Typography variant="caption" color="text.secondary" sx={{ fontSize: 11.2 }}>Orchestrator</Typography>
                </Stack>
                <Stack direction="row" spacing={0.5} alignItems="center">
                  <SmartToyOutlinedIcon sx={{ fontSize: 14, color: "primary.main" }} />
                  <Typography variant="caption" color="text.secondary" sx={{ fontSize: 11.2 }}>AI Agent</Typography>
                </Stack>
                <Stack direction="row" spacing={0.5} alignItems="center">
                  <PersonOutlineIcon sx={{ fontSize: 14, color: "warning.main" }} />
                  <Typography variant="caption" color="text.secondary" sx={{ fontSize: 11.2 }}>Human Gate</Typography>
                </Stack>
              </Stack>
            )}
          </Paper>

          {/* Floating Bottom-Right Pill: Zoom & Fit Controls */}
          <Paper
            elevation={3}
            sx={{
              position: "absolute",
              right: 16,
              bottom: 16,
              zIndex: 10,
              px: 0.75,
              py: 0.4,
              borderRadius: 99,
              bgcolor: pillSurface,
              border: 1,
              borderColor: "divider",
              display: "flex",
              alignItems: "center",
              gap: 0.25,
            }}
          >
            <Tooltip title="Zoom out">
              <IconButton size="small" onClick={() => adjustZoom(-0.1)} aria-label="Zoom out">
                <ZoomOutIcon fontSize="small" />
              </IconButton>
            </Tooltip>
            <Tooltip title="Reset to 85%">
              <Button
                size="small"
                onClick={() => setZoom(DEFAULT_ZOOM)}
                sx={{ minWidth: 46, px: 0.5, fontSize: 11.5, fontVariantNumeric: "tabular-nums", color: "text.primary" }}
              >
                {Math.round(zoom * 100)}%
              </Button>
            </Tooltip>
            <Tooltip title="Zoom in">
              <IconButton size="small" onClick={() => adjustZoom(0.1)} aria-label="Zoom in">
                <ZoomInIcon fontSize="small" />
              </IconButton>
            </Tooltip>
            <Divider orientation="vertical" flexItem sx={{ mx: 0.35, my: 0.5 }} />
            <Tooltip title="Fit entire workflow in view">
              <IconButton size="small" onClick={fitToScreen} aria-label="Fit workflow to screen">
                <FitScreenIcon fontSize="small" />
              </IconButton>
            </Tooltip>
          </Paper>
        </Box>

        {/* Sleek Slide-Over Node Inspector */}
        {selected && (
          <Paper
            elevation={4}
            sx={{
              width: { xs: "100%", md: 330 },
              flexShrink: 0,
              borderLeft: 1,
              borderColor: "divider",
              borderRadius: 0,
              p: 2.25,
              overflowY: "auto",
              display: "flex",
              flexDirection: "column",
              gap: 1.5,
              bgcolor: "background.paper",
              zIndex: 12,
            }}
          >
            <Stack direction="row" justifyContent="space-between" alignItems="flex-start" spacing={1}>
              <Box>
                <Typography variant="subtitle1" fontWeight={700} sx={{ lineHeight: 1.25 }}>
                  {selected.node.title}
                </Typography>
                <Typography variant="caption" color="text.secondary">
                  {(mode === "live" && selected.responsible) || selected.node.roleHint || (selected.node.kind === "orchestrator" ? "Orchestrator" : selected.node.kind === "human" ? "Human Gate" : "AI Agent")}
                </Typography>
              </Box>
              <IconButton size="small" onClick={() => setSelectedNodeId(null)} aria-label="Close inspector">
                <CloseIcon fontSize="small" />
              </IconButton>
            </Stack>

            {mode === "live" && (
              <Stack direction="row" spacing={0.75} alignItems="center" flexWrap="wrap" useFlexGap>
                <Chip
                  size="small"
                  label={selected.statusLabel}
                  color={
                    selected.status === "completed" ? "success"
                      : selected.status === "running" ? "info"
                        : selected.status === "waiting" ? "warning"
                          : selected.status === "blocked" ? "error"
                            : "default"
                  }
                />
                {selected.eventCount > 0 && (
                  <Chip size="small" variant="outlined" label={`${selected.eventCount} event${selected.eventCount === 1 ? "" : "s"}`} />
                )}
                {selected.lastAt && (
                  <Typography variant="caption" color="text.secondary">
                    {selected.lastAt.slice(0, 19).replace("T", " ")} UTC
                  </Typography>
                )}
              </Stack>
            )}

            {(mode === "baseline" || selected.tasks?.length !== 1) && (
              <Typography variant="body2" color="text.secondary">
                {mode === "baseline" ? selected.node.subtitle : selected.summary}
              </Typography>
            )}

            {selected.tools.length > 0 && (
              <>
                <Divider />
                <Stack direction="row" spacing={0.6} alignItems="center">
                  <BuildOutlinedIcon sx={{ fontSize: 14, color: "text.secondary" }} />
                  <Typography variant="caption" fontWeight={700} color="text.secondary" sx={{ textTransform: "uppercase" }}>
                    Tools
                  </Typography>
                </Stack>
                <Stack spacing={0.7}>
                  {selected.tools.map((t) => (
                    <Stack key={t.id} direction="row" justifyContent="space-between" alignItems="center">
                      <Typography variant="body2" sx={{ fontSize: 12.5 }}>{t.label}</Typography>
                      {mode === "live" && (
                        <Chip
                          size="small"
                          variant={t.status === "running" ? "filled" : "outlined"}
                          color={
                            t.status === "running" ? "info"
                              : t.status === "completed" && t.count > 0 ? "success"
                                : t.status === "blocked" ? "error"
                                  : t.status === "waiting" ? "warning"
                                    : "default"
                          }
                          label={t.count > 0 ? `${t.count}×` : t.status === "running" ? "Running" : "—"}
                          sx={{ height: 20, fontSize: 11 }}
                        />
                      )}
                    </Stack>
                  ))}
                </Stack>
              </>
            )}

            {mode === "live" && selected.detailLines.length > 0 && (
              <>
                <Divider />
                <Typography variant="caption" fontWeight={700} color="text.secondary" sx={{ textTransform: "uppercase" }}>
                  Activity
                </Typography>
                <Stack spacing={0.55}>
                  {selected.detailLines.map((line, idx) => (
                    <Typography key={idx} variant="caption" color="text.secondary" sx={{ lineHeight: 1.4 }}>
                      • {line}
                    </Typography>
                  ))}
                </Stack>
              </>
            )}

            {mode === "live" && selected.tasks?.map((task, idx) => {
              const pending = task.status === "pending";
              const single = selected.tasks?.length === 1;
              const allowed = task.action && d.permissions[task.action]?.allowed;
              const blocker = task.blocked_by?.join(" or ");
              const labels = { complete: "Complete", pending: "Pending", blocked: "Blocked", reused: "Reused", excepted: "Exception approved" };
              return (
                <Stack key={idx} spacing={0.6} sx={{ borderTop: 1, borderColor: "divider", py: 1 }}>
                  <Typography variant="body2" fontWeight={600} sx={{ overflowWrap: "anywhere" }}>{task.item}</Typography>
                  {!single && <Typography variant="caption" color={pending ? "warning.main" : task.status === "blocked" ? "error.main" : "success.main"}>
                    {labels[task.status]}
                  </Typography>}
                  {task.by && <Typography variant="caption">Completed by {personName(task.by)}</Typography>}
                  {blocker ? !single && <Typography variant="body2">Waiting on {blocker}</Typography> :
                    (pending || task.status === "blocked") && (!single || task.roles.length > 1) && (
                    <Typography variant="body2" color="text.secondary">{task.roles.join(" or ")}</Typography>
                  )}
                  {task.action === "authorise_pricing" && pending && (
                    <Typography variant="body2">The person who prepared this request cannot approve it.</Typography>
                  )}
                  {task.group === "pricing" && (blocker || task.action === "run_preparation") && (
                    <Typography variant="body2">Only Pricing Authority can approve new or changed pricing.</Typography>
                  )}
                  {task.action === "confirm_terms" && pending && (
                    <Typography variant="body2">The Case Owner can confirm unchanged terms. Any change requires Pricing Authority approval.</Typography>
                  )}
                  <Stack direction="row" flexWrap="wrap">
                    <Button size="small" onClick={() => {
                      onClose();
                      nav(`/cases/${d.sid}/${task.tab}`);
                    }}>{pending && allowed ? "Open" : "View"} {TAB_LABELS[task.tab] ?? task.tab}</Button>
                    {task.alternative && pending && d.permissions.authorise_exception?.allowed && (
                      <Button size="small" onClick={() => {
                        onClose();
                        nav(`/cases/${d.sid}/gate`);
                      }}>Review exception option</Button>
                    )}
                  </Stack>
                </Stack>
              );
            })}
            {selected.node.tab && (
              <Box sx={{ mt: "auto", pt: 1.5 }}>
                <Button
                  size="small"
                  variant="outlined"
                  fullWidth
                  endIcon={<OpenInNewIcon fontSize="small" />}
                  onClick={() => {
                    onClose();
                    nav(`/cases/${d.sid}/${selected.node.tab}`);
                  }}
                >
                  Open {TAB_LABELS[selected.node.tab] ?? selected.node.tab} tab
                </Button>
              </Box>
            )}
          </Paper>
        )}
      </Box>
    </Dialog>
  );
}

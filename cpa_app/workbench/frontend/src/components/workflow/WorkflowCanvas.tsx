import {
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
  useCallback,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Box, Chip, Paper, Stack, Tooltip, Typography } from "@mui/material";
import { alpha, keyframes, useTheme, type Theme } from "@mui/material/styles";
import AccountBalanceIcon from "@mui/icons-material/AccountBalance";
import AccountTreeIcon from "@mui/icons-material/AccountTree";
import ArticleIcon from "@mui/icons-material/Article";
import AssignmentTurnedInIcon from "@mui/icons-material/AssignmentTurnedIn";
import AutorenewIcon from "@mui/icons-material/Autorenew";
import BuildOutlinedIcon from "@mui/icons-material/BuildOutlined";
import CalculateIcon from "@mui/icons-material/Calculate";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import DescriptionIcon from "@mui/icons-material/Description";
import ErrorIcon from "@mui/icons-material/Error";
import FactCheckIcon from "@mui/icons-material/FactCheck";
import FolderOpenIcon from "@mui/icons-material/FolderOpen";
import GavelIcon from "@mui/icons-material/Gavel";
import HandshakeIcon from "@mui/icons-material/Handshake";
import HubIcon from "@mui/icons-material/Hub";
import ManageSearchIcon from "@mui/icons-material/ManageSearch";
import PaidIcon from "@mui/icons-material/Paid";
import PersonOutlineIcon from "@mui/icons-material/PersonOutline";
import PlaylistAddCheckIcon from "@mui/icons-material/PlaylistAddCheck";
import RadioButtonUncheckedIcon from "@mui/icons-material/RadioButtonUnchecked";
import RateReviewIcon from "@mui/icons-material/RateReview";
import RequestQuoteIcon from "@mui/icons-material/RequestQuote";
import RuleIcon from "@mui/icons-material/Rule";
import ScheduleIcon from "@mui/icons-material/Schedule";
import SecurityIcon from "@mui/icons-material/Security";
import SendIcon from "@mui/icons-material/Send";
import ShieldIcon from "@mui/icons-material/Shield";
import SmartToyOutlinedIcon from "@mui/icons-material/SmartToyOutlined";
import VerifiedUserIcon from "@mui/icons-material/VerifiedUser";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import {
  WORKFLOW_EDGES,
  WORKFLOW_NODES,
  WORKFLOW_STAGES,
  type IconKey,
  type NodeKind,
} from "./workflowConfig";
import type { DerivedWorkflow, NodeStatus } from "./workflowState";

const dashFlow = keyframes`
  from { stroke-dashoffset: 24; }
  to { stroke-dashoffset: 0; }
`;

const pulseGlow = keyframes`
  0% { box-shadow: 0 0 0 0 rgba(2, 136, 209, 0.42); }
  70% { box-shadow: 0 0 0 11px rgba(2, 136, 209, 0); }
  100% { box-shadow: 0 0 0 0 rgba(2, 136, 209, 0); }
`;

const spin = keyframes`
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
`;

const CARD_WIDTH = 246;

type Rect = { x: number; y: number; w: number; h: number };

function renderNodeIcon(key: IconKey): ReactNode {
  const sx = { fontSize: 18 };
  switch (key) {
    case "orchestrator":
    case "merge":
      return <HubIcon sx={sx} />;
    case "case_open":
      return <FolderOpenIcon sx={sx} />;
    case "intake":
      return <PlaylistAddCheckIcon sx={sx} />;
    case "entity":
      return <AccountBalanceIcon sx={sx} />;
    case "documents":
      return <DescriptionIcon sx={sx} />;
    case "screening":
      return <ShieldIcon sx={sx} />;
    case "dd_summary":
      return <FactCheckIcon sx={sx} />;
    case "bureau":
      return <ManageSearchIcon sx={sx} />;
    case "request":
      return <RequestQuoteIcon sx={sx} />;
    case "financial":
      return <CalculateIcon sx={sx} />;
    case "narrative":
      return <ArticleIcon sx={sx} />;
    case "gate":
      return <RuleIcon sx={sx} />;
    case "discrepancy":
      return <WarningAmberIcon sx={sx} />;
    case "disposition":
      return <SecurityIcon sx={sx} />;
    case "manual_checks":
      return <VerifiedUserIcon sx={sx} />;
    case "review":
      return <RateReviewIcon sx={sx} />;
    case "pricing":
      return <PaidIcon sx={sx} />;
    case "authorise":
      return <AssignmentTurnedInIcon sx={sx} />;
    case "submit":
      return <SendIcon sx={sx} />;
    case "credit":
      return <GavelIcon sx={sx} />;
    case "handoffs":
      return <HandshakeIcon sx={sx} />;
    case "conditions":
      return <FactCheckIcon sx={sx} />;
    case "closure":
      return <CheckCircleIcon sx={sx} />;
    default:
      return <AccountTreeIcon sx={sx} />;
  }
}

function kindIcon(kind: NodeKind): ReactNode {
  const sx = { fontSize: 12.5 };
  if (kind === "orchestrator") return <HubIcon sx={sx} />;
  if (kind === "human") return <PersonOutlineIcon sx={sx} />;
  return <SmartToyOutlinedIcon sx={sx} />;
}

function baselineAccent(kind: NodeKind, theme: Theme): string {
  if (kind === "orchestrator") return theme.palette.secondary.main;
  if (kind === "human") return theme.palette.warning.main;
  return theme.palette.primary.main;
}

function nodeColors(status: NodeStatus, kind: NodeKind, theme: Theme, isBaseline: boolean) {
  const isDark = theme.palette.mode === "dark";
  if (isBaseline) {
    const accent = baselineAccent(kind, theme);
    return {
      accent,
      border: alpha(accent, isDark ? 0.45 : 0.30),
      iconBg: alpha(accent, isDark ? 0.24 : 0.12),
      iconColor: isDark ? alpha(accent, 0.95) : accent,
      surfaceWash: alpha(accent, isDark ? 0.08 : 0.03),
    };
  }
  switch (status) {
    case "running":
      return {
        accent: theme.palette.info.main,
        border: theme.palette.info.main,
        iconBg: alpha(theme.palette.info.main, isDark ? 0.30 : 0.14),
        iconColor: isDark ? theme.palette.info.light : theme.palette.info.dark,
        surfaceWash: alpha(theme.palette.info.main, isDark ? 0.14 : 0.06),
      };
    case "completed":
      return {
        accent: theme.palette.success.main,
        border: alpha(theme.palette.success.main, isDark ? 0.72 : 0.60),
        iconBg: alpha(theme.palette.success.main, isDark ? 0.26 : 0.12),
        iconColor: isDark ? theme.palette.success.light : theme.palette.success.dark,
        surfaceWash: alpha(theme.palette.success.main, isDark ? 0.10 : 0.04),
      };
    case "waiting":
      return {
        accent: theme.palette.warning.main,
        border: alpha(theme.palette.warning.main, isDark ? 0.78 : 0.68),
        iconBg: alpha(theme.palette.warning.main, isDark ? 0.26 : 0.14),
        iconColor: isDark ? theme.palette.warning.light : theme.palette.warning.dark,
        surfaceWash: alpha(theme.palette.warning.main, isDark ? 0.12 : 0.05),
      };
    case "blocked":
      return {
        accent: theme.palette.error.main,
        border: alpha(theme.palette.error.main, isDark ? 0.85 : 0.75),
        iconBg: alpha(theme.palette.error.main, isDark ? 0.28 : 0.14),
        iconColor: isDark ? theme.palette.error.light : theme.palette.error.dark,
        surfaceWash: alpha(theme.palette.error.main, isDark ? 0.14 : 0.06),
      };
    default:
      return {
        accent: alpha(theme.palette.text.secondary, isDark ? 0.40 : 0.28),
        border: alpha(theme.palette.text.secondary, isDark ? 0.28 : 0.20),
        iconBg: alpha(theme.palette.text.secondary, isDark ? 0.14 : 0.08),
        iconColor: theme.palette.text.secondary,
        surfaceWash: "transparent",
      };
  }
}

function StatusIcon({ status }: { status: NodeStatus }) {
  if (status === "running") {
    return <AutorenewIcon sx={{ fontSize: 17, color: "info.main", animation: `${spin} 1.3s linear infinite` }} />;
  }
  if (status === "completed") return <CheckCircleIcon sx={{ fontSize: 17, color: "success.main" }} />;
  if (status === "waiting") return <ScheduleIcon sx={{ fontSize: 17, color: "warning.main" }} />;
  if (status === "blocked") return <ErrorIcon sx={{ fontSize: 17, color: "error.main" }} />;
  return <RadioButtonUncheckedIcon sx={{ fontSize: 15, color: "text.disabled" }} />;
}

export type WorkflowCanvasProps = {
  workflow: DerivedWorkflow;
  mode: "live" | "baseline";
  zoom: number;
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
  onZoomChange?: (nextZoom: number) => void;
  onMeasureContent?: (size: { width: number; height: number; viewportWidth: number; viewportHeight: number }) => void;
};

export default function WorkflowCanvas({
  workflow,
  mode,
  zoom,
  selectedNodeId,
  onSelectNode,
  onMeasureContent,
}: WorkflowCanvasProps) {
  const theme = useTheme();
  const isDark = theme.palette.mode === "dark";
  const isBaseline = mode === "baseline";

  const viewportRef = useRef<HTMLDivElement | null>(null);
  const contentRef = useRef<HTMLDivElement | null>(null);
  const nodeRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const [rects, setRects] = useState<Record<string, Rect>>({});
  const [contentSize, setContentSize] = useState({ width: 1600, height: 640 });
  const [panning, setPanning] = useState(false);
  const panStart = useRef({ x: 0, y: 0, scrollLeft: 0, scrollTop: 0, moved: false });

  // Build visible stages & nodes
  const activeStages = useMemo(() => {
    return WORKFLOW_STAGES.map((stage) => {
      const nodes = WORKFLOW_NODES.filter((n) => {
        if (n.stageId !== stage.id) return false;
        if (isBaseline) return true;
        return workflow.nodesById.get(n.id)?.visibleInLive !== false;
      });
      return { stage, nodes };
    }).filter((s) => s.nodes.length > 0);
  }, [workflow, isBaseline]);

  const visibleNodeIds = useMemo(() => {
    const s = new Set<string>();
    for (const stg of activeStages) {
      for (const n of stg.nodes) s.add(n.id);
    }
    return s;
  }, [activeStages]);

  const visibleKey = useMemo(() => Array.from(visibleNodeIds).join(","), [visibleNodeIds]);

  const visibleEdges = useMemo(
    () => WORKFLOW_EDGES.filter((e) => visibleNodeIds.has(e.from) && visibleNodeIds.has(e.to)),
    [visibleNodeIds],
  );

  // Measure actual DOM positions of every rendered card (immune to text wrapping or height changes)
  const measure = useCallback(() => {
    const root = contentRef.current;
    const vp = viewportRef.current;
    if (!root) return;
    const rootBox = root.getBoundingClientRect();
    const scale = zoom || 1;
    const nextRects: Record<string, Rect> = {};

    for (const id of visibleNodeIds) {
      const el = nodeRefs.current[id];
      if (!el) continue;
      const b = el.getBoundingClientRect();
      nextRects[id] = {
        x: (b.left - rootBox.left) / scale,
        y: (b.top - rootBox.top) / scale,
        w: b.width / scale,
        h: b.height / scale,
      };
    }

    const w = root.scrollWidth;
    const h = root.scrollHeight;
    setRects(nextRects);
    setContentSize({ width: w, height: h });
    if (vp && onMeasureContent) {
      onMeasureContent({
        width: w,
        height: h,
        viewportWidth: vp.clientWidth,
        viewportHeight: vp.clientHeight,
      });
    }
  }, [visibleNodeIds, zoom, onMeasureContent]);

  useLayoutEffect(() => {
    measure();
    const root = contentRef.current;
    const vp = viewportRef.current;
    if (!root || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => measure());
    ro.observe(root);
    if (vp) ro.observe(vp);
    return () => ro.disconnect();
  }, [measure, visibleKey, isBaseline]);

  // Smooth click-and-drag canvas panning (moves the scroll viewport, never individual nodes)
  const handleMouseDown = (e: ReactMouseEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    const target = e.target as HTMLElement;
    if (target.closest("[data-workflow-node='true']")) return;
    const vp = viewportRef.current;
    if (!vp) return;
    setPanning(true);
    panStart.current = {
      x: e.clientX,
      y: e.clientY,
      scrollLeft: vp.scrollLeft,
      scrollTop: vp.scrollTop,
      moved: false,
    };
  };

  const handleMouseMove = (e: ReactMouseEvent<HTMLDivElement>) => {
    if (!panning) return;
    const vp = viewportRef.current;
    if (!vp) return;
    const dx = e.clientX - panStart.current.x;
    const dy = e.clientY - panStart.current.y;
    if (Math.abs(dx) > 3 || Math.abs(dy) > 3) panStart.current.moved = true;
    vp.scrollLeft = panStart.current.scrollLeft - dx;
    vp.scrollTop = panStart.current.scrollTop - dy;
  };

  const stopPanning = () => setPanning(false);

  return (
    <Box
      ref={viewportRef}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={stopPanning}
      onMouseLeave={stopPanning}
      sx={{
        position: "relative",
        flex: 1,
        width: "100%",
        height: "100%",
        overflow: "auto",
        bgcolor: theme.palette.background.default,
        cursor: panning ? "grabbing" : "grab",
        userSelect: panning ? "none" : "auto",
      }}
    >
      {/* Scaled wrapper ensures scrollbars accurately cover the entire height & width */}
      <Box
        sx={{
          width: Math.max(Math.ceil(contentSize.width * zoom), 1),
          height: Math.max(Math.ceil(contentSize.height * zoom), 1),
          position: "relative",
        }}
      >
        <Box
          ref={contentRef}
          sx={{
            position: "absolute",
            top: 0,
            left: 0,
            display: "inline-flex",
            flexDirection: "row",
            alignItems: "stretch",
            gap: "76px",
            px: "44px",
            pt: "28px",
            pb: "84px",
            transform: `scale(${zoom})`,
            transformOrigin: "top left",
          }}
        >
          {/* SVG Bezier Connectors measured from real DOM card positions */}
          <svg
            width={contentSize.width}
            height={contentSize.height}
            style={{
              position: "absolute",
              top: 0,
              left: 0,
              pointerEvents: "none",
              overflow: "visible",
            }}
          >
            <defs>
              {[
                { id: "arrow-muted", color: alpha(theme.palette.text.secondary, isDark ? 0.50 : 0.42) },
                { id: "arrow-success", color: theme.palette.success.main },
                { id: "arrow-info", color: theme.palette.info.main },
                { id: "arrow-warning", color: theme.palette.warning.main },
                { id: "arrow-error", color: theme.palette.error.main },
              ].map((m) => (
                <marker
                  key={m.id}
                  id={m.id}
                  viewBox="0 0 10 10"
                  refX="8"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill={m.color} />
                </marker>
              ))}
            </defs>

            {visibleEdges.map((edge) => {
              const src = rects[edge.from];
              const dst = rects[edge.to];
              if (!src || !dst) return null;

              const x1 = src.x + src.w;
              const y1 = src.y + src.h / 2;
              const x2 = dst.x - 4;
              const y2 = dst.y + dst.h / 2;
              const dx = Math.max(36, (x2 - x1) * 0.5);
              const dPath = `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;

              const srcSt = workflow.nodesById.get(edge.from)?.status ?? "not_started";
              const dstSt = workflow.nodesById.get(edge.to)?.status ?? "not_started";

              let stroke = alpha(theme.palette.text.secondary, isDark ? 0.36 : 0.28);
              let marker = "url(#arrow-muted)";
              let dashed = false;
              let animated = false;
              let strokeWidth = 1.9;

              if (isBaseline) {
                stroke = alpha(theme.palette.text.secondary, isDark ? 0.44 : 0.36);
              } else if (dstSt === "running" || (srcSt === "running" && dstSt === "not_started")) {
                stroke = theme.palette.info.main;
                marker = "url(#arrow-info)";
                dashed = true;
                animated = true;
                strokeWidth = 2.5;
              } else if (dstSt === "blocked") {
                stroke = theme.palette.error.main;
                marker = "url(#arrow-error)";
                dashed = true;
                strokeWidth = 2.1;
              } else if (dstSt === "waiting") {
                stroke = theme.palette.warning.main;
                marker = "url(#arrow-warning)";
                dashed = true;
                strokeWidth = 2.1;
              } else if (srcSt === "completed" && dstSt === "completed") {
                stroke = theme.palette.success.main;
                marker = "url(#arrow-success)";
                strokeWidth = 2.2;
              } else if (srcSt === "completed") {
                stroke = alpha(theme.palette.success.main, isDark ? 0.58 : 0.50);
                marker = "url(#arrow-success)";
                dashed = true;
              }

              return (
                <path
                  key={`${edge.from}->${edge.to}`}
                  d={dPath}
                  fill="none"
                  stroke={stroke}
                  strokeWidth={strokeWidth}
                  strokeDasharray={dashed ? "7 5" : undefined}
                  markerEnd={marker}
                  style={animated ? { animation: `${dashFlow} 0.9s linear infinite` } : undefined}
                />
              );
            })}
          </svg>

          {/* True Flexbox Stage Columns — Guarantees Zero Overlap */}
          {activeStages.map(({ stage, nodes }) => (
            <Box
              key={stage.id}
              sx={{
                display: "flex",
                flexDirection: "column",
                width: CARD_WIDTH,
                flexShrink: 0,
                position: "relative",
                zIndex: 1,
              }}
            >
              {/* Clean Stage Header */}
              <Box sx={{ mb: 2, textAlign: "center" }}>
                <Typography
                  variant="caption"
                  sx={{
                    fontWeight: 700,
                    fontSize: 11,
                    letterSpacing: 0.5,
                    textTransform: "uppercase",
                    color: "text.secondary",
                    px: 1.25,
                    py: 0.35,
                    borderRadius: 1,
                    bgcolor: alpha(theme.palette.text.primary, isDark ? 0.07 : 0.045),
                    display: "inline-block",
                  }}
                >
                  {stage.title}
                </Typography>
              </Box>

              {/* Vertically centered cards inside this stage */}
              <Stack spacing={2.25} justifyContent="center" sx={{ flex: 1 }}>
                {nodes.map((def) => {
                  const state = workflow.nodesById.get(def.id);
                  const status: NodeStatus = isBaseline ? "not_started" : (state?.status ?? "not_started");
                  const colors = nodeColors(status, def.kind, theme, isBaseline);
                  const isSelected = selectedNodeId === def.id;

                  const executedTools = (state?.tools ?? []).filter((t) => t.count > 0 || t.status === "running");
                  const runningTool = executedTools.find((t) => t.status === "running");
                  const totalToolCalls = executedTools.reduce((acc, t) => acc + t.count, 0);

                  return (
                    <Paper
                      key={def.id}
                      ref={(el) => {
                        nodeRefs.current[def.id] = el;
                      }}
                      data-workflow-node="true"
                      elevation={isSelected ? 6 : isDark ? 2 : 1}
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectNode(def.id);
                      }}
                      sx={{
                        position: "relative",
                        width: CARD_WIDTH,
                        borderRadius: 2,
                        border: 1.5,
                        borderColor: isSelected ? theme.palette.primary.main : colors.border,
                        borderLeftWidth: 4.5,
                        borderLeftColor: isSelected ? theme.palette.primary.main : colors.accent,
                        bgcolor: "background.paper",
                        backgroundImage: colors.surfaceWash !== "transparent"
                          ? `linear-gradient(180deg, ${colors.surfaceWash} 0%, transparent 100%)`
                          : "none",
                        p: 1.4,
                        cursor: "pointer",
                        transition: "transform 0.16s ease, box-shadow 0.16s ease, border-color 0.16s ease",
                        animation: !isBaseline && status === "running" ? `${pulseGlow} 1.8s ease-out infinite` : undefined,
                        "&:hover": {
                          borderColor: theme.palette.primary.main,
                          transform: "translateY(-2px)",
                        },
                      }}
                    >
                      {/* Input port dot */}
                      {def.id !== "orchestrator_capture" && (
                        <Box
                          sx={{
                            position: "absolute",
                            left: -7,
                            top: "50%",
                            transform: "translateY(-50%)",
                            width: 9,
                            height: 9,
                            borderRadius: "50%",
                            bgcolor: "background.paper",
                            border: 2,
                            borderColor: colors.accent,
                          }}
                        />
                      )}
                      {/* Output port dot */}
                      {def.stageId !== "post_approval" && (
                        <Box
                          sx={{
                            position: "absolute",
                            right: -5,
                            top: "50%",
                            transform: "translateY(-50%)",
                            width: 9,
                            height: 9,
                            borderRadius: "50%",
                            bgcolor: "background.paper",
                            border: 2,
                            borderColor: colors.accent,
                          }}
                        />
                      )}

                      {/* Top row: Icon + Title + Status badge */}
                      <Stack direction="row" spacing={1.1} alignItems="center">
                        <Box
                          sx={{
                            width: 34,
                            height: 34,
                            borderRadius: 1.5,
                            display: "grid",
                            placeItems: "center",
                            flexShrink: 0,
                            bgcolor: colors.iconBg,
                            color: colors.iconColor,
                          }}
                        >
                          {renderNodeIcon(def.icon)}
                        </Box>

                        <Box sx={{ minWidth: 0, flex: 1 }}>
                          <Typography
                            variant="body2"
                            fontWeight={700}
                            sx={{ lineHeight: 1.25, wordBreak: "break-word" }}
                          >
                            {def.title}
                          </Typography>
                          <Stack direction="row" spacing={0.5} alignItems="center" sx={{ color: "text.secondary", mt: 0.2 }}>
                            {kindIcon(def.kind)}
                            <Typography
                              variant="caption"
                              color="text.secondary"
                              sx={{ fontSize: 10.8, lineHeight: 1.25, wordBreak: "break-word" }}
                            >
                              {def.roleHint || (def.kind === "orchestrator" ? "Orchestrator" : def.kind === "human" ? "Human" : "AI Agent")}
                            </Typography>
                          </Stack>
                        </Box>

                        {!isBaseline && (
                          <Tooltip title={state?.statusLabel || status}>
                            <Box sx={{ display: "flex", alignItems: "center", flexShrink: 0 }}>
                              <StatusIcon status={status} />
                            </Box>
                          </Tooltip>
                        )}
                      </Stack>

                      {/* Subtitle / live summary */}
                      <Typography
                        variant="caption"
                        color="text.secondary"
                        sx={{
                          display: "block",
                          mt: 1,
                          lineHeight: 1.35,
                          fontSize: 11.4,
                        }}
                      >
                        {isBaseline ? def.subtitle : (state?.summary || def.subtitle)}
                      </Typography>

                      {/* Compact tool pill row (Live mode only — keeps cards airy & Baseline ultra-simple) */}
                      {!isBaseline && (runningTool || totalToolCalls > 0) && (
                        <Stack direction="row" spacing={0.6} alignItems="center" sx={{ mt: 1 }}>
                          {runningTool ? (
                            <Chip
                              size="small"
                              color="info"
                              icon={<AutorenewIcon sx={{ fontSize: "13px !important", animation: `${spin} 1.3s linear infinite` }} />}
                              label={runningTool.label}
                              sx={{ height: 22, fontSize: 11, fontWeight: 600 }}
                            />
                          ) : (
                            <Chip
                              size="small"
                              variant="outlined"
                              icon={<BuildOutlinedIcon sx={{ fontSize: "13px !important" }} />}
                              label={`${executedTools.length} tool${executedTools.length === 1 ? "" : "s"} · ${totalToolCalls} call${totalToolCalls === 1 ? "" : "s"}`}
                              sx={{
                                height: 22,
                                fontSize: 10.8,
                                borderColor: alpha(colors.accent, 0.45),
                                color: "text.secondary",
                              }}
                            />
                          )}
                        </Stack>
                      )}
                    </Paper>
                  );
                })}
              </Stack>
            </Box>
          ))}
        </Box>
      </Box>
    </Box>
  );
}

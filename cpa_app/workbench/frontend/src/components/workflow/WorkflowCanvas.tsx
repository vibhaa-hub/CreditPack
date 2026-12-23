import {
  memo,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { alpha, keyframes, useTheme, type Theme } from "@mui/material/styles";
import AccountBalanceIcon from "@mui/icons-material/AccountBalance";
import AccountTreeIcon from "@mui/icons-material/AccountTree";
import ArticleIcon from "@mui/icons-material/Article";
import AssignmentTurnedInIcon from "@mui/icons-material/AssignmentTurnedIn";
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
import PlaylistAddCheckIcon from "@mui/icons-material/PlaylistAddCheck";
import RadioButtonUncheckedIcon from "@mui/icons-material/RadioButtonUnchecked";
import RateReviewIcon from "@mui/icons-material/RateReview";
import RequestQuoteIcon from "@mui/icons-material/RequestQuote";
import RuleIcon from "@mui/icons-material/Rule";
import ScheduleIcon from "@mui/icons-material/Schedule";
import SecurityIcon from "@mui/icons-material/Security";
import SendIcon from "@mui/icons-material/Send";
import ShieldIcon from "@mui/icons-material/Shield";
import VerifiedUserIcon from "@mui/icons-material/VerifiedUser";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import {
  WORKFLOW_EDGES,
  WORKFLOW_NODES,
  WORKFLOW_STAGES,
  type IconKey,
  type NodeKind,
  type WorkflowNodeDef,
} from "./workflowConfig";
import type { DerivedNodeState, DerivedWorkflow, NodeStatus } from "./workflowState";

import { Box } from "@mui/material";

const blink = keyframes`
  0%, 100% { opacity: 1; }
  50% { opacity: 0.2; }
`;

const CARD_W = 260;
const CARD_H = 132;
const COL_GAP = 56;
const ROW_GAP = 16;
const PAD_X = 32;
const PAD_TOP = 24;
const PAD_BOTTOM = 76;
const HEADER_H = 34;

type Rect = { x: number; y: number; w: number; h: number };

const ICON_SX = { fontSize: 17 };

function renderNodeIcon(key: IconKey): ReactNode {
  switch (key) {
    case "orchestrator":
    case "merge":
      return <HubIcon sx={ICON_SX} />;
    case "case_open":
      return <FolderOpenIcon sx={ICON_SX} />;
    case "intake":
      return <PlaylistAddCheckIcon sx={ICON_SX} />;
    case "entity":
      return <AccountBalanceIcon sx={ICON_SX} />;
    case "documents":
      return <DescriptionIcon sx={ICON_SX} />;
    case "screening":
      return <ShieldIcon sx={ICON_SX} />;
    case "dd_summary":
      return <FactCheckIcon sx={ICON_SX} />;
    case "bureau":
      return <ManageSearchIcon sx={ICON_SX} />;
    case "request":
      return <RequestQuoteIcon sx={ICON_SX} />;
    case "financial":
      return <CalculateIcon sx={ICON_SX} />;
    case "narrative":
      return <ArticleIcon sx={ICON_SX} />;
    case "gate":
      return <RuleIcon sx={ICON_SX} />;
    case "discrepancy":
      return <WarningAmberIcon sx={ICON_SX} />;
    case "disposition":
      return <SecurityIcon sx={ICON_SX} />;
    case "manual_checks":
      return <VerifiedUserIcon sx={ICON_SX} />;
    case "review":
      return <RateReviewIcon sx={ICON_SX} />;
    case "pricing":
      return <PaidIcon sx={ICON_SX} />;
    case "authorise":
      return <AssignmentTurnedInIcon sx={ICON_SX} />;
    case "submit":
      return <SendIcon sx={ICON_SX} />;
    case "credit":
      return <GavelIcon sx={ICON_SX} />;
    case "handoffs":
      return <HandshakeIcon sx={ICON_SX} />;
    case "conditions":
      return <FactCheckIcon sx={ICON_SX} />;
    case "closure":
      return <CheckCircleIcon sx={ICON_SX} />;
    default:
      return <AccountTreeIcon sx={ICON_SX} />;
  }
}

function baselineAccent(kind: NodeKind, theme: Theme): string {
  if (kind === "orchestrator") return theme.palette.secondary.main;
  if (kind === "human") return theme.palette.warning.main;
  return theme.palette.primary.main;
}

function nodeColors(kind: NodeKind, theme: Theme) {
  const isDark = theme.palette.mode === "dark";
  const accent = baselineAccent(kind, theme);
  return {
    accent,
    border: alpha(accent, isDark ? 0.45 : 0.30),
    iconBg: alpha(accent, isDark ? 0.22 : 0.11),
    iconColor: isDark ? alpha(accent, 0.95) : accent,
  };
}

function StatusIcon({ status }: { status: NodeStatus }) {
  if (status === "running") {
    return (
      <Box
        component="span"
        sx={{
          width: 16,
          height: 16,
          display: "inline-grid",
          placeItems: "center",
        }}
      >
        <Box
          component="span"
          sx={(theme) => ({
            width: 9,
            height: 9,
            borderRadius: "50%",
            bgcolor: "info.main",
            boxShadow: `0 0 0 2.5px ${alpha(theme.palette.info.main, 0.25)}`,
            animation: `${blink} 1.1s ease-in-out infinite`,
          })}
        />
      </Box>
    );
  }
  if (status === "completed") return <CheckCircleIcon sx={{ fontSize: 16, color: "success.main" }} />;
  if (status === "waiting") return <ScheduleIcon sx={{ fontSize: 16, color: "warning.main" }} />;
  if (status === "blocked") return <ErrorIcon sx={{ fontSize: 16, color: "error.main" }} />;
  return <RadioButtonUncheckedIcon sx={{ fontSize: 14, color: "text.disabled" }} />;
}

type CardProps = {
  def: WorkflowNodeDef;
  rect: Rect;
  state?: DerivedNodeState;
  isBaseline: boolean;
  isSelected: boolean;
  theme: Theme;
  onSelect: (id: string) => void;
};

const WorkflowNodeCard = memo(function WorkflowNodeCard({
  def,
  rect,
  state,
  isBaseline,
  isSelected,
  theme,
  onSelect,
}: CardProps) {
  const status: NodeStatus = isBaseline ? "not_started" : (state?.status ?? "not_started");
  const colors = nodeColors(def.kind, theme);
  const executedTools = (state?.tools ?? []).filter((t) => t.count > 0 || t.status === "running");
  const runningTool = executedTools.find((t) => t.status === "running");
  const totalCalls = executedTools.reduce((acc, t) => acc + t.count, 0);

  return (
    <div
      data-workflow-node="true"
      role="button"
      tabIndex={0}
      onKeyDown={event => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelect(def.id);
        }
      }}
      onClick={(e) => {
        e.stopPropagation();
        onSelect(def.id);
      }}
      style={{
        position: "absolute",
        left: rect.x,
        top: rect.y,
        width: rect.w,
        height: rect.h,
        boxSizing: "border-box",
        borderRadius: 10,
        border: `1.5px solid ${isSelected ? theme.palette.primary.main : colors.border}`,
        borderLeft: `4px solid ${isSelected ? theme.palette.primary.main : colors.accent}`,
        backgroundColor: theme.palette.background.paper,
        boxShadow: isSelected
          ? `0 0 0 2px ${alpha(theme.palette.primary.main, 0.25)}`
          : "0 1px 2px rgba(0,0,0,0.06)",
        padding: "10px 11px",
        cursor: "pointer",
        display: "flex",
        flexDirection: "column",
        justifyContent: "space-between",
        overflow: "hidden",
      }}
    >
      <div style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
        <div
          style={{
            width: 30,
            height: 30,
            borderRadius: 7,
            display: "grid",
            placeItems: "center",
            flexShrink: 0,
            backgroundColor: colors.iconBg,
            color: colors.iconColor,
          }}
        >
          {renderNodeIcon(def.icon)}
        </div>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div
            style={{
              fontSize: 14,
              fontWeight: 700,
              lineHeight: 1.25,
              color: theme.palette.text.primary,
              overflowWrap: "break-word",
            }}
            title={def.title}
          >
            {def.title}
          </div>
          <div
            title={(!isBaseline && state?.responsible) || def.roleHint}
            style={{
              display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical", overflow: "hidden",
              fontSize: 12.5,
              fontWeight: def.kind === "human" ? 600 : 400,
              lineHeight: 1.3,
              color: def.kind === "human" ? theme.palette.primary.main : theme.palette.text.secondary,
              marginTop: 2,
              overflowWrap: "break-word",
            }}
          >
            {(!isBaseline && state?.responsible) || def.roleHint || (def.kind === "orchestrator" ? "Orchestrator" : def.kind === "human" ? "Human Gate" : "AI Agent")}
          </div>
        </div>
        {!isBaseline && (
          <div title={state?.statusLabel || status} style={{ display: "flex", alignItems: "center", flexShrink: 0, paddingTop: 2 }}>
            <StatusIcon status={status} />
          </div>
        )}
      </div>

      <div
        style={{
          fontSize: 12.5,
          lineHeight: 1.3,
          color: theme.palette.text.secondary,
          display: "-webkit-box",
          WebkitLineClamp: 2,
          WebkitBoxOrient: "vertical",
          overflow: "hidden",
        }}
        title={isBaseline ? def.subtitle : (state?.summary || def.subtitle)}
      >
        {isBaseline ? def.subtitle : (state?.summary || def.subtitle)}
      </div>

      {!isBaseline && (runningTool || totalCalls > 0) && (
        <div
          style={{
            fontSize: 10.5,
            fontWeight: runningTool ? 600 : 500,
            color: runningTool ? theme.palette.info.main : theme.palette.text.secondary,
            whiteSpace: "nowrap",
            overflow: "hidden",
            textOverflow: "ellipsis",
          }}
        >
          {runningTool
            ? `Running: ${runningTool.label}`
            : `${executedTools.length} tool${executedTools.length === 1 ? "" : "s"} · ${totalCalls} call${totalCalls === 1 ? "" : "s"}`}
        </div>
      )}
    </div>
  );
});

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
  const [panning, setPanning] = useState(false);
  const panStart = useRef({ x: 0, y: 0, scrollLeft: 0, scrollTop: 0 });

  const layout = useMemo(() => {
    const activeStages = WORKFLOW_STAGES.map((stage) => {
      const nodes = WORKFLOW_NODES.filter((n) => {
        if (n.stageId !== stage.id) return false;
        if (isBaseline) return true;
        return workflow.nodesById.get(n.id)?.visibleInLive !== false;
      });
      return { stage, nodes };
    }).filter((s) => s.nodes.length > 0);

    const maxNodes = Math.max(1, ...activeStages.map((s) => s.nodes.length));
    const trackH = maxNodes * CARD_H + (maxNodes - 1) * ROW_GAP;
    const width = PAD_X * 2 + activeStages.length * CARD_W + Math.max(0, activeStages.length - 1) * COL_GAP;
    const height = PAD_TOP + HEADER_H + trackH + PAD_BOTTOM;

    const rects: Record<string, Rect> = {};
    const stageHeaders: { id: string; title: string; x: number; y: number }[] = [];
    const visibleIds = new Set<string>();

    activeStages.forEach(({ stage, nodes }, colIdx) => {
      const colX = PAD_X + colIdx * (CARD_W + COL_GAP);
      stageHeaders.push({ id: stage.id, title: stage.title, x: colX, y: PAD_TOP });
      const colH = nodes.length * CARD_H + (nodes.length - 1) * ROW_GAP;
      const startY = PAD_TOP + HEADER_H + (trackH - colH) / 2;
      nodes.forEach((n, rowIdx) => {
        visibleIds.add(n.id);
        rects[n.id] = {
          x: colX,
          y: startY + rowIdx * (CARD_H + ROW_GAP),
          w: CARD_W,
          h: CARD_H,
        };
      });
    });

    const edges = WORKFLOW_EDGES.filter((e) => visibleIds.has(e.from) && visibleIds.has(e.to));
    if (visibleIds.has("post_closure") && !visibleIds.has("post_conditions")) {
      edges.push({ from: "post_handoffs", to: "post_closure" });
    }
    if (!WORKFLOW_NODES.some(n => n.stageId === "human_reviews" && visibleIds.has(n.id))) {
      edges.push({ from: "pack_validation_agent", to: "pack_transmit_agent" });
    }
    const nodes = activeStages.flatMap((s) => s.nodes);
    return { width, height, rects, stageHeaders, edges, nodes };
  }, [workflow, isBaseline]);

  useEffect(() => {
    const vp = viewportRef.current;
    if (vp && onMeasureContent) {
      onMeasureContent({
        width: layout.width,
        height: layout.height,
        viewportWidth: vp.clientWidth,
        viewportHeight: vp.clientHeight,
      });
    }
  }, [layout.width, layout.height, onMeasureContent]);

  const handleMouseDown = (e: ReactMouseEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    if ((e.target as HTMLElement).closest("[data-workflow-node='true']")) return;
    const vp = viewportRef.current;
    if (!vp) return;
    setPanning(true);
    panStart.current = { x: e.clientX, y: e.clientY, scrollLeft: vp.scrollLeft, scrollTop: vp.scrollTop };
  };

  const handleMouseMove = (e: ReactMouseEvent<HTMLDivElement>) => {
    if (!panning) return;
    const vp = viewportRef.current;
    if (!vp) return;
    vp.scrollLeft = panStart.current.scrollLeft - (e.clientX - panStart.current.x);
    vp.scrollTop = panStart.current.scrollTop - (e.clientY - panStart.current.y);
  };

  const stopPanning = () => setPanning(false);

  return (
    <div
      ref={viewportRef}
      onMouseDown={handleMouseDown}
      onMouseMove={handleMouseMove}
      onMouseUp={stopPanning}
      onMouseLeave={stopPanning}
      style={{
        position: "relative",
        flex: 1,
        width: "100%",
        height: "100%",
        overflow: "auto",
        backgroundColor: theme.palette.background.default,
        cursor: panning ? "grabbing" : "grab",
        userSelect: panning ? "none" : "auto",
      }}
    >
      <div
        style={{
          width: Math.max(Math.ceil(layout.width * zoom), 1),
          height: Math.max(Math.ceil(layout.height * zoom), 1),
          position: "relative",
        }}
      >
        <div
          style={{
            position: "absolute",
            top: 0,
            left: 0,
            width: layout.width,
            height: layout.height,
            transform: `scale(${zoom})`,
            transformOrigin: "top left",
          }}
        >
          <svg
            width={layout.width}
            height={layout.height}
            style={{ position: "absolute", top: 0, left: 0, pointerEvents: "none" }}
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

            {layout.edges.map((edge) => {
              const src = layout.rects[edge.from];
              const dst = layout.rects[edge.to];
              if (!src || !dst) return null;
              const x1 = src.x + src.w;
              const y1 = src.y + src.h / 2;
              const x2 = dst.x - 4;
              const y2 = dst.y + dst.h / 2;
              const dx = Math.max(28, (x2 - x1) * 0.48);
              const dPath = src.x === dst.x
                ? `M ${src.x + src.w / 2} ${src.y + src.h} V ${dst.y - 3}`
                : `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;

              const srcSt = workflow.nodesById.get(edge.from)?.status ?? "not_started";
              const dstSt = workflow.nodesById.get(edge.to)?.status ?? "not_started";

              let stroke = alpha(theme.palette.text.secondary, isDark ? 0.36 : 0.28);
              let marker = "url(#arrow-muted)";
              let dashed = false;
              let strokeWidth = 1.8;

              if (isBaseline) {
                stroke = alpha(theme.palette.text.secondary, isDark ? 0.44 : 0.36);
              } else if (dstSt === "running" || (srcSt === "running" && dstSt === "not_started")) {
                stroke = theme.palette.info.main;
                marker = "url(#arrow-info)";
                dashed = true;
                strokeWidth = 2.3;
              } else if (dstSt === "blocked") {
                stroke = theme.palette.error.main;
                marker = "url(#arrow-error)";
                dashed = true;
                strokeWidth = 2;
              } else if (dstSt === "waiting") {
                stroke = theme.palette.warning.main;
                marker = "url(#arrow-warning)";
                dashed = true;
                strokeWidth = 2;
              } else if (srcSt === "completed" && dstSt === "completed") {
                stroke = theme.palette.success.main;
                marker = "url(#arrow-success)";
                strokeWidth = 2.1;
              } else if (srcSt === "completed") {
                stroke = alpha(theme.palette.success.main, isDark ? 0.56 : 0.48);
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
                  strokeDasharray={dashed ? "6 4" : undefined}
                  markerEnd={marker}
                />
              );
            })}
          </svg>

          {layout.stageHeaders.map((h) => (
            <div
              key={h.id}
              style={{
                position: "absolute",
                left: h.x,
                top: h.y,
                width: CARD_W,
                textAlign: "center",
                fontSize: 10.5,
                fontWeight: 700,
                letterSpacing: 0.45,
                textTransform: "uppercase",
                color: theme.palette.text.secondary,
              }}
            >
              <span
                style={{
                  padding: "3px 9px",
                  borderRadius: 6,
                  backgroundColor: alpha(theme.palette.text.primary, isDark ? 0.07 : 0.045),
                }}
              >
                {h.title}
              </span>
            </div>
          ))}

          {layout.nodes.map((def) => (
            <WorkflowNodeCard
              key={def.id}
              def={def}
              rect={layout.rects[def.id]}
              state={workflow.nodesById.get(def.id)}
              isBaseline={isBaseline}
              isSelected={selectedNodeId === def.id}
              theme={theme}
              onSelect={onSelectNode}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

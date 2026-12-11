import type { ReactElement, ReactNode } from "react";
import { Box, Button, Card, CardContent, CardHeader, Chip, Link, Tooltip, Typography } from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorIcon from "@mui/icons-material/Error";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import InfoOutlinedIcon from "@mui/icons-material/InfoOutlined";
import RadioButtonUncheckedIcon from "@mui/icons-material/RadioButtonUnchecked";
import LockOutlinedIcon from "@mui/icons-material/LockOutlined";
import DescriptionOutlinedIcon from "@mui/icons-material/DescriptionOutlined";
import { docUrl, type Perm } from "../api";
import { GATE, nice, whoCan } from "../words";

export type Tone = "success" | "warning" | "error" | "info" | "default";

// colour is never the only signal: every tone has its own icon
const ICON: Record<Tone, ReactElement> = {
  success: <CheckCircleIcon />, warning: <WarningAmberIcon />, error: <ErrorIcon />,
  info: <InfoOutlinedIcon />, default: <RadioButtonUncheckedIcon />,
};

export function StatusChip({ tone, label, variant = "filled" }: { tone: Tone; label: ReactNode; variant?: "filled" | "outlined" }) {
  return <Chip size="small" color={tone} variant={variant} icon={ICON[tone]} label={label} />;
}

export const gateTone = (g: string | null | undefined): Tone =>
  g === "PASS" ? "success" : g === "ADVISORY" ? "warning" : g === "BLOCKED" || g === "BLOCK" ? "error" : "default";

export function GateChip({ gate }: { gate: string | null | undefined }) {
  return <StatusChip tone={gateTone(gate)} label={gate ? GATE[gate] ?? gate : "Not checked yet"} variant={gate ? "filled" : "outlined"} />;
}

export function RunChip({ state }: { state: string }) {
  const tone: Tone = state === "running" || state === "waiting" ? "info" : state === "failed" || state === "interrupted" ? "error"
    : state === "finished" ? "success" : "default";
  return <StatusChip tone={tone} variant="outlined" label={nice(state)} />;
}

/** Tone for a check-register or handoff status. */
export const statusTone = (s: string): Tone =>
  ["complete", "closed", "satisfied", "resolved", "clear"].includes(s) ? "success"
    : ["hold", "halted", "true_match", "failed"].includes(s) ? "error" : "warning";

/** An action the person cannot take: the button stays visible, disabled, and says who can. */
export function Locked({ button, perm }: { button: ReactNode; perm?: Perm }) {
  const hint = whoCan(perm?.reason) || "You can't do this on this case";
  return (
    <Tooltip title={hint}>
      <span><Button size="small" variant="outlined" disabled startIcon={<LockOutlinedIcon />}>{button}</Button></span>
    </Tooltip>
  );
}

/** A case document, opened in a new tab. */
export function DocLink({ sid, docId, name }: { sid: string; docId?: string | null; name?: string | null }) {
  if (!docId) return <>{name ?? "—"}</>;
  return (
    <Link href={docUrl(sid, docId)} target="_blank" rel="noopener noreferrer" underline="hover"
      sx={{ display: "inline-flex", alignItems: "center", gap: 0.4, wordBreak: "break-all" }}>
      <DescriptionOutlinedIcon sx={{ fontSize: 15 }} />{name || docId}
    </Link>
  );
}

export function Section({ title, action, children, sub }: { title: ReactNode; action?: ReactNode; children: ReactNode; sub?: ReactNode }) {
  return (
    <Card sx={{ mb: 2 }}>
      <CardHeader title={title} subheader={sub} action={action} titleTypographyProps={{ variant: "h6", fontSize: 16 }}
        subheaderTypographyProps={{ variant: "body2" }} sx={{ pb: 0 }} />
      <CardContent>{children}</CardContent>
    </Card>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <Typography color="text.secondary" variant="body2">{children}</Typography>;
}

export function KV({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <Box component="dl" sx={{ display: "grid", gridTemplateColumns: "minmax(140px, max-content) 1fr", gap: "6px 16px", m: 0 }}>
      {rows.map(([k, v]) => (
        <Box key={k} sx={{ display: "contents" }}>
          <Typography component="dt" variant="body2" color="text.secondary">{k}</Typography>
          <Typography component="dd" variant="body2" sx={{ m: 0 }}>{v ?? "—"}</Typography>
        </Box>
      ))}
    </Box>
  );
}

import type { ReactNode } from "react";
import { Box, Card, Typography, useTheme, type SxProps, type Theme } from "@mui/material";

export type OptionATone = "stone" | "emerald" | "amber" | "error" | "teal";

export type OptionAPalette = {
  dark: boolean;
  cardBg: string;
  cardBorder: string;
  trayBg: string;
  trayBorder: string;
  tileBg: string;
  tileBorder: string;
  divider: string;
  ink: string;
  inkProse: string;
  inkSub: string;
  inkMuted: string;
  pillBg: string;
  pillBorder: string;
  pillText: string;
  emerald: string;
  emeraldHover: string;
  emeraldText: string;
  emeraldBg: string;
  emeraldBorder: string;
  amberAccent: string;
  amberText: string;
  amberBg: string;
  amberBorder: string;
  errorText: string;
  errorBg: string;
  errorBorder: string;
  tealText: string;
  tealBg: string;
  tealBorder: string;
  btnBg: string;
  btnBorder: string;
  btnHoverBg: string;
  rowHover: string;
};

const LIGHT_PALETTE: OptionAPalette = {
  dark: false,
  cardBg: "#FFFFFF",
  cardBorder: "#DFDCD3",
  trayBg: "#F8F7F3",
  trayBorder: "#E8E5DD",
  tileBg: "#FFFFFF",
  tileBorder: "#E5E2D9",
  divider: "#ECE9E1",
  ink: "#181A17",
  inkProse: "#242723",
  inkSub: "#5C615B",
  inkMuted: "#777C76",
  pillBg: "#F4F2EC",
  pillBorder: "#DDD9CE",
  pillText: "#262925",
  emerald: "#134E3A",
  emeraldHover: "#0E3D2D",
  emeraldText: "#146C43",
  emeraldBg: "#EBF7F0",
  emeraldBorder: "#BCE3CE",
  amberAccent: "#C77D12",
  amberText: "#9A5B00",
  amberBg: "#FEF5E6",
  amberBorder: "#F2D7A8",
  errorText: "#B42318",
  errorBg: "#FEF0EE",
  errorBorder: "#F5C6C1",
  tealText: "#1B5E6E",
  tealBg: "#EDF6F8",
  tealBorder: "#C3DFE6",
  btnBg: "#FFFFFF",
  btnBorder: "#CFCBC0",
  btnHoverBg: "#F6F5F0",
  rowHover: "#FAF9F6",
};

const DARK_PALETTE: OptionAPalette = {
  dark: true,
  cardBg: "#1B1E1C",
  cardBorder: "rgba(255,255,255,0.09)",
  trayBg: "#141716",
  trayBorder: "rgba(255,255,255,0.07)",
  tileBg: "#1B1E1C",
  tileBorder: "rgba(255,255,255,0.08)",
  divider: "rgba(255,255,255,0.08)",
  ink: "#F2F1EC",
  inkProse: "#E5E4DE",
  inkSub: "#A2A8A3",
  inkMuted: "#7E8580",
  pillBg: "#242826",
  pillBorder: "rgba(255,255,255,0.12)",
  pillText: "#E2E1DB",
  emerald: "#1E7A56",
  emeraldHover: "#258F66",
  emeraldText: "#5CD19C",
  emeraldBg: "rgba(47, 163, 118, 0.15)",
  emeraldBorder: "rgba(47, 163, 118, 0.34)",
  amberAccent: "#E5A93B",
  amberText: "#F2BE63",
  amberBg: "rgba(240, 185, 90, 0.14)",
  amberBorder: "rgba(240, 185, 90, 0.34)",
  errorText: "#F4877C",
  errorBg: "rgba(242, 125, 114, 0.15)",
  errorBorder: "rgba(242, 125, 114, 0.38)",
  tealText: "#6CD0E4",
  tealBg: "rgba(95, 194, 214, 0.12)",
  tealBorder: "rgba(95, 194, 214, 0.30)",
  btnBg: "#222624",
  btnBorder: "rgba(255,255,255,0.16)",
  btnHoverBg: "#2A2F2C",
  rowHover: "rgba(255,255,255,0.03)",
};

const MONO_FONT = "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, 'Liberation Mono', monospace";

type SxSingle = Exclude<SxProps<Theme>, ReadonlyArray<unknown>>;

function mergeSx(base: SxSingle, sx?: SxProps<Theme>): SxProps<Theme> {
  if (!sx) return base;
  if (Array.isArray(sx)) {
    return [base, ...sx];
  }
  return [base, sx as SxSingle];
}

function pillColors(p: OptionAPalette, tone: OptionATone) {
  switch (tone) {
    case "emerald":
      return { bg: p.emeraldBg, border: p.emeraldBorder, text: p.emeraldText };
    case "amber":
      return { bg: p.amberBg, border: p.amberBorder, text: p.amberText };
    case "error":
      return { bg: p.errorBg, border: p.errorBorder, text: p.errorText };
    case "teal":
      return { bg: p.tealBg, border: p.tealBorder, text: p.tealText };
    case "stone":
    default:
      return { bg: p.pillBg, border: p.pillBorder, text: p.pillText };
  }
}

function stripeColor(p: OptionAPalette, tone: "emerald" | "amber" | "error" | "teal") {
  switch (tone) {
    case "emerald":
      return p.emerald;
    case "amber":
      return p.amberAccent;
    case "error":
      return p.errorText;
    case "teal":
      return p.tealText;
  }
}

export function useOptionAPalette(): OptionAPalette {
  const theme = useTheme();
  return theme.palette.mode === "dark" ? DARK_PALETTE : LIGHT_PALETTE;
}

export function OptionAPill({
  children,
  tone = "stone",
  mono = false,
  icon,
  sx,
}: {
  children: ReactNode;
  tone?: OptionATone;
  mono?: boolean;
  icon?: ReactNode;
  sx?: SxProps<Theme>;
}) {
  const p = useOptionAPalette();
  const c = pillColors(p, tone);

  return (
    <Box
      component="span"
      sx={mergeSx(
        {
          display: "inline-flex",
          alignItems: "center",
          gap: 0.6,
          px: 1.25,
          py: "3px",
          borderRadius: "999px",
          border: `1px solid ${c.border}`,
          bgcolor: c.bg,
          color: c.text,
          fontSize: 12,
          fontWeight: 600,
          lineHeight: 1.35,
          letterSpacing: mono ? "0.01em" : "0.005em",
          whiteSpace: "nowrap",
          maxWidth: "100%",
          ...(mono ? { fontFamily: MONO_FONT, fontVariantNumeric: "tabular-nums" as const } : {}),
        },
        sx,
      )}
    >
      {icon ? (
        <Box
          component="span"
          sx={{
            display: "inline-flex",
            alignItems: "center",
            flexShrink: 0,
            "& svg": { fontSize: 14 },
          }}
        >
          {icon}
        </Box>
      ) : null}
      {children}
    </Box>
  );
}

export function OptionACard({
  id,
  accentStripe,
  sx,
  children,
}: {
  id?: string;
  accentStripe?: "emerald" | "amber" | "error" | "teal";
  sx?: SxProps<Theme>;
  children: ReactNode;
}) {
  const p = useOptionAPalette();

  return (
    <Card
      id={id}
      variant="outlined"
      sx={mergeSx(
        {
          borderRadius: "12px",
          backgroundImage: "none",
          bgcolor: p.cardBg,
          border: `1px solid ${p.cardBorder}`,
          boxShadow: p.dark
            ? "none"
            : "0 1px 2px rgba(24, 26, 23, 0.04), 0 1px 3px rgba(24, 26, 23, 0.03)",
          overflow: "hidden",
          ...(accentStripe
            ? {
                borderLeftWidth: "3.5px",
                borderLeftStyle: "solid" as const,
                borderLeftColor: stripeColor(p, accentStripe),
              }
            : {}),
        },
        sx,
      )}
    >
      {children}
    </Card>
  );
}

export function OptionACardHeader({
  title,
  subtitle,
  badge,
  action,
  sx,
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  badge?: ReactNode;
  action?: ReactNode;
  sx?: SxProps<Theme>;
}) {
  const p = useOptionAPalette();

  return (
    <Box
      sx={mergeSx(
        {
          display: "flex",
          alignItems: { xs: "flex-start", sm: "center" },
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: 1.5,
          px: { xs: 2, sm: 2.5 },
          py: 2,
          borderBottom: `1px solid ${p.divider}`,
        },
        sx,
      )}
    >
      <Box sx={{ minWidth: 0, flex: "1 1 240px" }}>
        <Box sx={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 1 }}>
          <Typography
            component="h3"
            sx={{
              m: 0,
              fontSize: 15.5,
              fontWeight: 650,
              lineHeight: 1.35,
              letterSpacing: "-0.01em",
              color: p.ink,
            }}
          >
            {title}
          </Typography>
          {badge}
        </Box>
        {subtitle ? (
          <Typography
            component="div"
            sx={{
              mt: 0.4,
              fontSize: 13,
              lineHeight: 1.45,
              color: p.inkSub,
            }}
          >
            {subtitle}
          </Typography>
        ) : null}
      </Box>
      {action ? (
        <Box
          sx={{
            display: "flex",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 1,
            flexShrink: 0,
          }}
        >
          {action}
        </Box>
      ) : null}
    </Box>
  );
}

export function OptionAInsetTray({
  sx,
  children,
}: {
  sx?: SxProps<Theme>;
  children: ReactNode;
}) {
  const p = useOptionAPalette();

  return (
    <Box
      sx={mergeSx(
        {
          bgcolor: p.trayBg,
          border: `1px solid ${p.trayBorder}`,
          borderRadius: "10px",
          p: { xs: 1.5, sm: 2 },
        },
        sx,
      )}
    >
      {children}
    </Box>
  );
}

export function OptionACardFooter({
  left,
  right,
  sx,
}: {
  left?: ReactNode;
  right?: ReactNode;
  sx?: SxProps<Theme>;
}) {
  const p = useOptionAPalette();

  return (
    <Box
      sx={mergeSx(
        {
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: 1.5,
          px: { xs: 2, sm: 2.5 },
          py: 1.5,
          bgcolor: p.trayBg,
          borderTop: `1px solid ${p.divider}`,
        },
        sx,
      )}
    >
      {left ? (
        <Box sx={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 1, minWidth: 0 }}>
          {left}
        </Box>
      ) : null}
      {right ? (
        <Box sx={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: 1, ml: "auto" }}>
          {right}
        </Box>
      ) : null}
    </Box>
  );
}

export function optionAOutlinedButtonSx(
  p: OptionAPalette,
  tone: "neutral" | "error" = "neutral",
): SxProps<Theme> {
  const isError = tone === "error";

  return {
    borderRadius: "8px",
    textTransform: "none",
    fontSize: 13,
    fontWeight: 600,
    lineHeight: 1.25,
    boxShadow: "none",
    border: "1px solid",
    borderColor: isError ? p.errorBorder : p.btnBorder,
    bgcolor: isError ? p.errorBg : p.btnBg,
    color: isError ? p.errorText : p.ink,
    px: 1.5,
    py: 0.75,
    transition: "background-color 140ms ease, border-color 140ms ease, color 140ms ease",
    "&:hover": {
      boxShadow: "none",
      borderColor: isError ? p.errorBorder : p.btnBorder,
      bgcolor: isError
        ? p.dark
          ? "rgba(242, 125, 114, 0.22)"
          : "#FDE3E0"
        : p.btnHoverBg,
    },
    "&.Mui-disabled": {
      opacity: 0.55,
      borderColor: p.divider,
      color: p.inkMuted,
      bgcolor: "transparent",
    },
  };
}

export function optionAPrimaryButtonSx(p: OptionAPalette): SxProps<Theme> {
  return {
    borderRadius: "8px",
    textTransform: "none",
    fontSize: 13,
    fontWeight: 600,
    lineHeight: 1.25,
    boxShadow: "none",
    border: "1px solid transparent",
    bgcolor: p.emerald,
    color: "#FFFFFF",
    px: 1.75,
    py: 0.75,
    transition: "background-color 140ms ease, border-color 140ms ease, opacity 140ms ease",
    "&:hover": {
      boxShadow: "none",
      bgcolor: p.emeraldHover,
    },
    "&.Mui-disabled": {
      bgcolor: p.dark ? "rgba(255,255,255,0.08)" : "#E5E2D9",
      color: p.inkMuted,
      boxShadow: "none",
    },
  };
}

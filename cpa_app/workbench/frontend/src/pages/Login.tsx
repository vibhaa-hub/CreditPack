import { useEffect, useState, type FormEvent } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  Alert, Box, Button, Divider, IconButton, InputAdornment, Stack, TextField, Tooltip, Typography,
} from "@mui/material";
import AccountBalanceIcon from "@mui/icons-material/AccountBalance";
import AutorenewIcon from "@mui/icons-material/Autorenew";
import ChevronLeftIcon from "@mui/icons-material/ChevronLeft";
import ChevronRightIcon from "@mui/icons-material/ChevronRight";
import DarkModeIcon from "@mui/icons-material/DarkMode";
import DescriptionOutlinedIcon from "@mui/icons-material/DescriptionOutlined";
import FactCheckOutlinedIcon from "@mui/icons-material/FactCheckOutlined";
import LightModeIcon from "@mui/icons-material/LightMode";
import VerifiedUserOutlinedIcon from "@mui/icons-material/VerifiedUserOutlined";
import VisibilityOffOutlinedIcon from "@mui/icons-material/VisibilityOffOutlined";
import VisibilityOutlinedIcon from "@mui/icons-material/VisibilityOutlined";
import { api, ApiError } from "../api";
import { useColorMode } from "../theme";

/** Default auto-advance interval for the login feature carousel (milliseconds). Adjust as needed. */
export const CAROUSEL_INTERVAL_MS = 4000;

const LOGIN_DRAFT_KEY = "cpa-login-draft";

type ChipTone = "emerald" | "ochre" | "teal" | "claret";

type Slide = {
  tag: string;
  accent: ChipTone;
  title: string;
  body: string;
  highlights: { label: string; tone: ChipTone }[];
};

const SLIDES: Slide[] = [
  {
    tag: "One Workspace",
    accent: "emerald",
    title: "Everything in one credit pack, from day one",
    body: "Turns scattered dealer emails, spreadsheets, and financial statements into one clear, source-backed credit application ready for review.",
    highlights: [
      { label: "Centralised Documents", tone: "emerald" },
      { label: "Structured Pack Drafts", tone: "teal" },
      { label: "Clear Readiness Checklist", tone: "ochre" },
    ],
  },
  {
    tag: "Smarter Follow-Up Reviews",
    accent: "ochre",
    title: "Carry forward recent checks—without repeating work",
    body: "When a dealer returns for a periodic review or facility update, recently approved company and director checks are carried forward automatically—while pausing safely whenever new alerts or changes need review.",
    highlights: [
      { label: "Live Companies House & Screening", tone: "teal" },
      { label: "Verified Financial Figures", tone: "emerald" },
      { label: "Clear Role Sign-Offs", tone: "claret" },
    ],
  },
  {
    tag: "Live Verification",
    accent: "teal",
    title: "Company checks and financial figures you can trust",
    body: "Cross-checks Companies House records, sanctions and news screening, and financial ratios side-by-side so differences are caught and resolved before Credit review.",
    highlights: [
      { label: "Companies House Lookup", tone: "teal" },
      { label: "Sanctions & News Screening", tone: "ochre" },
      { label: "Financial Reconciliation", tone: "emerald" },
    ],
  },
  {
    tag: "Built-In Governance",
    accent: "claret",
    title: "Clear accountability at every approval step",
    body: "Routes each action to the right role—Case Owners, Onboarding, Financial Crime, Pricing, Credit, and Operations—with live progress tracking and a complete decision history.",
    highlights: [
      { label: "Role-Based Approvals", tone: "claret" },
      { label: "Live Stage Tracking", tone: "teal" },
      { label: "Complete Case History", tone: "emerald" },
    ],
  },
];

function readDraft(): { username: string; password: string } {
  try {
    const raw = sessionStorage.getItem(LOGIN_DRAFT_KEY);
    if (!raw) return { username: "", password: "" };
    const parsed = JSON.parse(raw);
    return {
      username: typeof parsed?.username === "string" ? parsed.username : "",
      password: typeof parsed?.password === "string" ? parsed.password : "",
    };
  } catch {
    return { username: "", password: "" };
  }
}

function writeDraft(username: string, password: string) {
  try {
    if (!username && !password) {
      sessionStorage.removeItem(LOGIN_DRAFT_KEY);
    } else {
      sessionStorage.setItem(LOGIN_DRAFT_KEY, JSON.stringify({ username, password }));
    }
  } catch {
    /* ignore storage quota / private-mode failures */
  }
}

function clearDraft() {
  try {
    sessionStorage.removeItem(LOGIN_DRAFT_KEY);
  } catch {
    /* ignore */
  }
}

export default function Login({ carouselIntervalMs = CAROUSEL_INTERVAL_MS }: { carouselIntervalMs?: number }) {
  const [initial] = useState(readDraft);
  const [username, setU] = useState(initial.username);
  const [password, setP] = useState(initial.password);
  const [showPass, setShowPass] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [slideIdx, setSlideIdx] = useState(0);
  const [paused, setPaused] = useState(false);
  const qc = useQueryClient();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const { mode, toggle } = useColorMode();
  const dark = mode === "dark";

  useEffect(() => {
    writeDraft(username, password);
  }, [username, password]);

  useEffect(() => {
    if (paused || carouselIntervalMs <= 0) return;
    const id = window.setInterval(() => {
      setSlideIdx((i) => (i + 1) % SLIDES.length);
    }, carouselIntervalMs);
    return () => window.clearInterval(id);
  }, [paused, carouselIntervalMs, slideIdx]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const cleanUser = username.trim();
    const cleanPass = password.trim();
    if (!cleanUser || !cleanPass) {
      setError("Please enter both your username and password.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.login(cleanUser, cleanPass);
      clearDraft();
      await qc.invalidateQueries({ queryKey: ["me"] });
      const next = params.get("next");
      nav(next && next.startsWith("/") && next !== "/login" ? next : "/", { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  };

  const tones: Record<ChipTone, { bar: string; bg: string; border: string; text: string; dot: string }> = dark
    ? {
      emerald: { bar: "#2FA376", bg: "rgba(47, 163, 118, 0.15)", border: "rgba(47, 163, 118, 0.34)", text: "#6AD6A8", dot: "#34B380" },
      ochre: { bar: "#E5A93B", bg: "rgba(229, 169, 59, 0.15)", border: "rgba(229, 169, 59, 0.34)", text: "#F2BE63", dot: "#E5A93B" },
      teal: { bar: "#3CA9BF", bg: "rgba(60, 169, 191, 0.15)", border: "rgba(60, 169, 191, 0.34)", text: "#6FD1E3", dot: "#3CA9BF" },
      claret: { bar: "#D96B78", bg: "rgba(217, 107, 120, 0.15)", border: "rgba(217, 107, 120, 0.34)", text: "#ED8E99", dot: "#D96B78" },
    }
    : {
      emerald: { bar: "#134E3A", bg: "#EDF5F1", border: "#C3DED1", text: "#134E3A", dot: "#146C43" },
      ochre: { bar: "#B4690E", bg: "#FEF5E6", border: "#F0D5A8", text: "#9A5B00", dot: "#B4690E" },
      teal: { bar: "#0F5464", bg: "#EDF6F8", border: "#C2DFE6", text: "#0F5464", dot: "#0F5464" },
      claret: { bar: "#8B2635", bg: "#F9EEF0", border: "#E8C3C9", text: "#8B2635", dot: "#8B2635" },
    };

  const slide = SLIDES[slideIdx];
  const slideTone = tones[slide.accent];
  const SlideIcon = slide.accent === "emerald"
    ? DescriptionOutlinedIcon
    : slide.accent === "ochre"
      ? AutorenewIcon
      : slide.accent === "teal"
        ? FactCheckOutlinedIcon
        : VerifiedUserOutlinedIcon;

  const gridLine = dark ? "rgba(255,255,255,0.035)" : "rgba(24, 26, 23, 0.04)";
  const ink = dark ? "#F2F1EC" : "#181A17";
  const inkSub = dark ? "#A2A8A3" : "#575C56";
  const inkMuted = dark ? "#7F8681" : "#6A6F69";
  const dividerColor = dark ? "rgba(255,255,255,0.08)" : "#E2DFD7";

  return (
    <Box
      sx={{
        minHeight: "100vh",
        display: "flex",
        flexDirection: { xs: "column-reverse", md: "row" },
        bgcolor: dark ? "#141615" : "#F5F3EC",
      }}
    >
      {/* Left Editorial Showcase Panel */}
      <Box
        sx={{
          flex: { xs: "1 1 auto", md: "1 1 63%" },
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          px: { xs: 3, sm: 5, lg: 7.5 },
          py: { xs: 4, md: 4.5 },
          bgcolor: dark ? "#141615" : "#F5F3EC",
          backgroundImage: `linear-gradient(to right, ${gridLine} 1px, transparent 1px), linear-gradient(to bottom, ${gridLine} 1px, transparent 1px)`,
          backgroundSize: "72px 72px",
        }}
      >
        {/* Top Brand Lockup */}
        <Stack direction="row" spacing={1.5} alignItems="center" flexWrap="wrap" useFlexGap>
          <Box
            sx={{
              width: 36,
              height: 36,
              borderRadius: "9px",
              bgcolor: dark ? "#1E7A56" : "#134E3A",
              color: "#FFFFFF",
              display: "grid",
              placeItems: "center",
              flexShrink: 0,
            }}
          >
            <AccountBalanceIcon sx={{ fontSize: 20 }} />
          </Box>
          <Typography
            variant="h6"
            sx={{ fontSize: 18, fontWeight: 750, letterSpacing: "-0.02em", color: ink }}
          >
            Credit Pack Workbench
          </Typography>
          <Box
            component="span"
            sx={{
              px: 1.35,
              py: 0.35,
              borderRadius: "999px",
              bgcolor: dark ? "rgba(255,255,255,0.06)" : "#EAE6DC",
              border: "1px solid",
              borderColor: dark ? "rgba(255,255,255,0.1)" : "#DFDAD0",
              color: inkSub,
              fontSize: 12,
              fontWeight: 600,
              lineHeight: 1.3,
            }}
          >
            Commercial Lending Platform
          </Box>
        </Stack>

        {/* Center Hero + Lightweight Multi-Color Carousel */}
        <Box sx={{ my: { xs: 4, md: 3 }, maxWidth: 680 }}>
          <Typography
            sx={{
              fontSize: 11.5,
              fontWeight: 750,
              letterSpacing: "0.09em",
              textTransform: "uppercase",
              color: tones.ochre.text,
              mb: 1.25,
            }}
          >
            Commercial Credit Preparation
          </Typography>
          <Typography
            component="h1"
            sx={{
              fontSize: { xs: 28, sm: 34, lg: 38 },
              fontWeight: 800,
              letterSpacing: "-0.03em",
              lineHeight: 1.15,
              color: ink,
              mb: 1.75,
            }}
          >
            Prepare complete credit packs faster—without chasing files across teams.
          </Typography>
          <Typography
            sx={{
              fontSize: { xs: 14.5, sm: 15.5 },
              lineHeight: 1.6,
              color: inkSub,
              maxWidth: 610,
              mb: 3.5,
            }}
          >
            Brings dealer documents, company checks, financials, and team sign-offs into one clear
            workspace—so every application reaches Credit complete and ready for decision.
          </Typography>

          {/* Elevated Multi-Color Carousel Card */}
          <Box
            onMouseEnter={() => setPaused(true)}
            onMouseLeave={() => setPaused(false)}
            sx={{
              borderRadius: "14px",
              bgcolor: dark ? "#1C1F1D" : "#FFFFFF",
              border: "1px solid",
              borderColor: dark ? "rgba(255,255,255,0.09)" : "#DFDCD3",
              borderTop: "4px solid",
              borderTopColor: slideTone.bar,
              boxShadow: dark ? "0 10px 28px rgba(0,0,0,0.32)" : "0 8px 26px rgba(24, 24, 20, 0.06)",
              p: { xs: 2.5, sm: 3.25 },
              transition: "border-top-color 240ms ease",
            }}
          >
            <Stack direction="row" justifyContent="space-between" alignItems="center" spacing={1.5} sx={{ mb: 2 }}>
              <Box
                component="span"
                sx={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 0.75,
                  px: 1.35,
                  py: 0.45,
                  borderRadius: "999px",
                  bgcolor: slideTone.bg,
                  border: "1px solid",
                  borderColor: slideTone.border,
                  color: slideTone.text,
                  fontSize: 12.5,
                  fontWeight: 700,
                  lineHeight: 1.2,
                }}
              >
                <SlideIcon sx={{ fontSize: 15 }} />
                <span>{`0${slideIdx + 1} / 0${SLIDES.length} · ${slide.tag}`}</span>
              </Box>

              <Stack direction="row" spacing={0.75}>
                <IconButton
                  size="small"
                  aria-label="Previous highlight"
                  onClick={() => setSlideIdx((i) => (i - 1 + SLIDES.length) % SLIDES.length)}
                  sx={{
                    width: 30,
                    height: 30,
                    borderRadius: "8px",
                    border: "1px solid",
                    borderColor: dark ? "rgba(255,255,255,0.12)" : "#DDD9D0",
                    bgcolor: dark ? "#222624" : "#FAF9F6",
                    color: inkSub,
                    "&:hover": { bgcolor: dark ? "#2A2F2C" : "#F0EEE8", color: ink },
                  }}
                >
                  <ChevronLeftIcon sx={{ fontSize: 18 }} />
                </IconButton>
                <IconButton
                  size="small"
                  aria-label="Next highlight"
                  onClick={() => setSlideIdx((i) => (i + 1) % SLIDES.length)}
                  sx={{
                    width: 30,
                    height: 30,
                    borderRadius: "8px",
                    border: "1px solid",
                    borderColor: dark ? "rgba(255,255,255,0.12)" : "#DDD9D0",
                    bgcolor: dark ? "#222624" : "#FAF9F6",
                    color: inkSub,
                    "&:hover": { bgcolor: dark ? "#2A2F2C" : "#F0EEE8", color: ink },
                  }}
                >
                  <ChevronRightIcon sx={{ fontSize: 18 }} />
                </IconButton>
              </Stack>
            </Stack>

            <Typography
              sx={{
                fontSize: { xs: 18, sm: 20 },
                fontWeight: 750,
                letterSpacing: "-0.015em",
                lineHeight: 1.3,
                color: ink,
                mb: 1,
              }}
            >
              {slide.title}
            </Typography>
            <Typography
              sx={{
                fontSize: 14,
                lineHeight: 1.6,
                color: inkSub,
                minHeight: { sm: 68 },
                mb: 2.25,
              }}
            >
              {slide.body}
            </Typography>

            <Stack direction="row" spacing={1} flexWrap="wrap" useFlexGap>
              {slide.highlights.map((h) => {
                const t = tones[h.tone];
                return (
                  <Box
                    key={h.label}
                    component="span"
                    sx={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 0.75,
                      px: 1.3,
                      py: 0.45,
                      borderRadius: "999px",
                      bgcolor: t.bg,
                      border: "1px solid",
                      borderColor: t.border,
                      color: t.text,
                      fontSize: 12.5,
                      fontWeight: 600,
                      lineHeight: 1.25,
                    }}
                  >
                    <Box component="span" sx={{ width: 6, height: 6, borderRadius: "50%", bgcolor: t.dot }} />
                    <span>{h.label}</span>
                  </Box>
                );
              })}
            </Stack>
          </Box>

          {/* Color-Coded Slide Indicators */}
          <Stack direction="row" spacing={1} justifyContent="center" alignItems="center" sx={{ mt: 2 }}>
            {SLIDES.map((s, idx) => {
              const active = idx === slideIdx;
              const t = tones[s.accent];
              return (
                <Box
                  key={s.tag}
                  component="button"
                  type="button"
                  aria-label={`Show slide ${idx + 1}: ${s.tag}`}
                  aria-current={active ? "true" : undefined}
                  onClick={() => setSlideIdx(idx)}
                  sx={{
                    p: 0,
                    border: 0,
                    cursor: "pointer",
                    height: 8,
                    width: active ? 28 : 8,
                    borderRadius: "999px",
                    bgcolor: active ? t.bar : (dark ? "rgba(255,255,255,0.22)" : t.dot),
                    opacity: active ? 1 : 0.42,
                    transition: "width 200ms ease, opacity 200ms ease",
                    "&:hover": { opacity: 0.85 },
                  }}
                />
              );
            })}
          </Stack>
        </Box>

        {/* Bottom Governance Footer */}
        <Typography variant="caption" sx={{ fontSize: 12.5, color: inkMuted }}>
          Built for Case Owners, Analysts, Credit &amp; Operations &nbsp;·&nbsp; Full Decision History &nbsp;·&nbsp; Live Progress Tracking
        </Typography>
      </Box>

      {/* Right Sign-In Panel */}
      <Box
        sx={{
          flex: { xs: "0 0 auto", md: "0 0 37%" },
          minWidth: { md: 410 },
          maxWidth: { md: 540 },
          display: "flex",
          flexDirection: "column",
          bgcolor: dark ? "#1A1D1B" : "#FFFFFF",
          borderLeft: { md: "1px solid" },
          borderLeftColor: { md: dividerColor },
          borderTop: "3px solid",
          borderTopColor: dark ? "#2FA376" : "#134E3A",
          px: { xs: 3, sm: 5 },
          py: 3,
        }}
      >
        {/* Top-Right Theme Toggle */}
        <Box sx={{ display: "flex", justifyContent: "flex-end" }}>
          <Tooltip title={dark ? "Light theme" : "Dark theme"}>
            <IconButton
              onClick={toggle}
              aria-label="toggle theme"
              sx={{
                width: 36,
                height: 36,
                borderRadius: "8px",
                border: "1px solid",
                borderColor: dark ? "rgba(255,255,255,0.12)" : "#DDD9D0",
                bgcolor: dark ? "#222624" : "#FFFFFF",
                color: dark ? "#D6D8D4" : "#3E423E",
                "&:hover": {
                  bgcolor: dark ? "#2A2F2C" : "#F5F4EF",
                  borderColor: dark ? "rgba(255,255,255,0.2)" : "#C9C4B8",
                },
              }}
            >
              {dark ? <LightModeIcon sx={{ fontSize: 19 }} /> : <DarkModeIcon sx={{ fontSize: 19 }} />}
            </IconButton>
          </Tooltip>
        </Box>

        {/* Vertically Centered Sign-In Form */}
        <Box
          component="form"
          onSubmit={submit}
          sx={{
            my: "auto",
            py: { xs: 4, md: 3 },
            width: "100%",
            maxWidth: 360,
            mx: "auto",
          }}
        >
          <Typography
            component="h2"
            sx={{ fontSize: 26, fontWeight: 750, letterSpacing: "-0.02em", color: ink }}
          >
            Sign in
          </Typography>
          <Typography variant="body2" sx={{ mt: 0.75, mb: 3, fontSize: 14, color: inkSub, lineHeight: 1.5 }}>
            Enter your workbench username and password to view your cases and tasks.
          </Typography>

          <Stack spacing={2.25}>
            {error && (
              <Alert severity="error" sx={{ borderRadius: "8px" }}>
                {error}
              </Alert>
            )}

            <Box>
              <Typography
                component="label"
                htmlFor="login-username"
                sx={{ display: "block", fontSize: 13, fontWeight: 600, color: ink, mb: 0.75 }}
              >
                Username
              </Typography>
              <TextField
                id="login-username"
                fullWidth
                size="small"
                placeholder="Enter your username"
                value={username}
                onChange={(e) => setU(e.target.value)}
                onBlur={() => setU((v) => v.trim())}
                autoComplete="username"
                required
                sx={{
                  "& .MuiOutlinedInput-root": {
                    borderRadius: "8px",
                    bgcolor: dark ? "#141716" : "#FFFFFF",
                    "& fieldset": { borderColor: dark ? "rgba(255,255,255,0.14)" : "#CFCBC0" },
                    "&:hover fieldset": { borderColor: dark ? "rgba(255,255,255,0.26)" : "#ABA69B" },
                    "&.Mui-focused fieldset": { borderColor: dark ? "#2FA376" : "#134E3A" },
                  },
                }}
              />
            </Box>

            <Box>
              <Typography
                component="label"
                htmlFor="login-password"
                sx={{ display: "block", fontSize: 13, fontWeight: 600, color: ink, mb: 0.75 }}
              >
                Password
              </Typography>
              <TextField
                id="login-password"
                fullWidth
                size="small"
                type={showPass ? "text" : "password"}
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setP(e.target.value)}
                autoComplete="current-password"
                required
                slotProps={{
                  input: {
                    endAdornment: (
                      <InputAdornment position="end">
                        <IconButton
                          size="small"
                          edge="end"
                          aria-label={showPass ? "Hide password" : "Show password"}
                          onClick={() => setShowPass((s) => !s)}
                          sx={{ color: inkMuted }}
                        >
                          {showPass ? <VisibilityOffOutlinedIcon sx={{ fontSize: 19 }} /> : <VisibilityOutlinedIcon sx={{ fontSize: 19 }} />}
                        </IconButton>
                      </InputAdornment>
                    ),
                  },
                }}
                sx={{
                  "& input::-ms-reveal, & input::-ms-clear": { display: "none" },
                  "& .MuiOutlinedInput-root": {
                    borderRadius: "8px",
                    bgcolor: dark ? "#141716" : "#FFFFFF",
                    "& fieldset": { borderColor: dark ? "rgba(255,255,255,0.14)" : "#CFCBC0" },
                    "&:hover fieldset": { borderColor: dark ? "rgba(255,255,255,0.26)" : "#ABA69B" },
                    "&.Mui-focused fieldset": { borderColor: dark ? "#2FA376" : "#134E3A" },
                  },
                }}
              />
            </Box>

            <Button
              type="submit"
              variant="contained"
              size="large"
              disabled={busy}
              sx={{
                mt: 0.5,
                py: 1.2,
                borderRadius: "8px",
                fontSize: 14.5,
                fontWeight: 650,
                bgcolor: dark ? "#1E7A56" : "#134E3A",
                color: "#FFFFFF",
                "&:hover": { bgcolor: dark ? "#258F66" : "#0E3D2D" },
              }}
            >
              {busy ? "Signing in..." : "Sign in"}
            </Button>

            <Divider sx={{ borderColor: dividerColor, pt: 0.5 }} />

            <Typography variant="caption" sx={{ fontSize: 12.5, lineHeight: 1.55, color: inkMuted }}>
              Every action you take is recorded under your name to maintain a clear, complete case history.
            </Typography>
          </Stack>
        </Box>
      </Box>
    </Box>
  );
}

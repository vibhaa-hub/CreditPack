import { useState, type ReactNode } from "react";
import { Link as RouterLink, useLocation } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AppBar, Avatar, Box, Button, ButtonBase, Chip, Container, Divider, IconButton, ListItemText, Menu, MenuItem,
  Toolbar, Tooltip, Typography } from "@mui/material";
import AccountBalanceIcon from "@mui/icons-material/AccountBalance";
import AddIcon from "@mui/icons-material/Add";
import DarkModeIcon from "@mui/icons-material/DarkMode";
import KeyboardArrowDownIcon from "@mui/icons-material/KeyboardArrowDown";
import LightModeIcon from "@mui/icons-material/LightMode";
import { api, type Me } from "../api";
import { useColorMode } from "../theme";

export default function Layout({ me, children }: { me: Me; children: ReactNode }) {
  const loc = useLocation();
  const qc = useQueryClient();
  const { mode, toggle } = useColorMode();
  const dark = mode === "dark";
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const queue = useQuery({ queryKey: ["queue"], queryFn: api.queue, refetchInterval: 20_000 });
  const n = queue.data?.items.length ?? 0;
  const initials = me.user.display_name.split(" ").map((p) => p[0]).join("").slice(0, 2);
  const isActive = (to: string) =>
    to === "/"
      ? loc.pathname === "/" || (loc.pathname.startsWith("/cases/") && loc.pathname !== "/cases/new")
      : loc.pathname === to;

  const nav = (to: string, text: ReactNode) => {
    const active = isActive(to);
    return (
      <Button
        component={RouterLink}
        to={to}
        sx={{
          px: 1.5,
          py: 0.65,
          minWidth: "auto",
          borderRadius: "8px",
          fontSize: 14,
          lineHeight: 1.3,
          fontWeight: active ? 650 : 500,
          color: active ? (dark ? "#6AD6A8" : "#134E3A") : (dark ? "#B5BBB6" : "#4A4F4A"),
          bgcolor: active ? (dark ? "rgba(47, 163, 118, 0.16)" : "#EDF5F1") : "transparent",
          "&:hover": {
            bgcolor: active ? (dark ? "rgba(47, 163, 118, 0.22)" : "#E2EFE8") : (dark ? "rgba(255,255,255,0.06)" : "#F3F2EC"),
            color: active ? (dark ? "#7EE0B5" : "#0E3D2D") : (dark ? "#F2F1EC" : "#181A17"),
          },
        }}
      >
        {text}
      </Button>
    );
  };
  const signOut = async () => { await api.logout(); qc.clear(); window.location.href = "/login"; };

  return (
    <Box sx={{ minHeight: "100vh", bgcolor: dark ? "#121413" : "#F7F6F2" }}>
      <AppBar
        position="sticky"
        color="default"
        elevation={0}
        sx={{
          bgcolor: dark ? "#171918" : "#FFFFFF",
          backgroundImage: "none",
          borderTop: "3px solid",
          borderTopColor: dark ? "#2FA376" : "#134E3A",
          borderBottom: "1px solid",
          borderBottomColor: dark ? "rgba(255,255,255,0.08)" : "#E2DFD7",
          boxShadow: dark ? "none" : "0 1px 2px rgba(24, 24, 20, 0.03)",
        }}
      >
        <Toolbar sx={{ gap: 1, minHeight: { xs: 58, sm: 62 }, px: { xs: 2, sm: 3 }, flexWrap: "wrap" }}>
          <Box
            component={RouterLink}
            to="/"
            sx={{
              display: "inline-flex",
              alignItems: "center",
              gap: 1.25,
              textDecoration: "none",
              color: dark ? "#F2F1EC" : "#181A17",
              mr: 0.5,
            }}
          >
            <Box
              sx={{
                width: 34,
                height: 34,
                borderRadius: "8px",
                bgcolor: dark ? "#1E7A56" : "#134E3A",
                color: "#FFFFFF",
                display: "grid",
                placeItems: "center",
                flexShrink: 0,
              }}
            >
              <AccountBalanceIcon sx={{ fontSize: 19 }} />
            </Box>
            <Typography
              variant="h6"
              sx={{
                fontSize: { xs: 15.5, sm: 16.5 },
                fontWeight: 700,
                letterSpacing: "-0.015em",
                color: "inherit",
                whiteSpace: "nowrap",
              }}
            >
              Credit Pack Workbench
            </Typography>
          </Box>

          <Divider
            orientation="vertical"
            flexItem
            sx={{
              display: { xs: "none", sm: "block" },
              my: 2,
              mx: 0.75,
              borderColor: dark ? "rgba(255,255,255,0.1)" : "#E2DFD7",
            }}
          />

          {nav("/", "Cases")}
          {nav(
            "/queue",
            <Box component="span" sx={{ display: "inline-flex", alignItems: "center", gap: 0.85 }}>
              <span>My queue</span>
              {n > 0 && (
                <Box
                  component="span"
                  sx={{
                    px: 0.75,
                    minWidth: 20,
                    height: 20,
                    borderRadius: "999px",
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: 11.5,
                    fontWeight: 700,
                    lineHeight: 1,
                    bgcolor: dark ? "#D9534F" : "#C53028",
                    color: "#FFFFFF",
                  }}
                >
                  {n > 99 ? "99+" : n}
                </Box>
              )}
            </Box>,
          )}

          <Box sx={{ flexGrow: 1 }} />

          {me.can.create_case && (
            <Button
              component={RouterLink}
              to="/cases/new"
              variant="contained"
              startIcon={<AddIcon sx={{ fontSize: 18 }} />}
              sx={{
                bgcolor: dark ? "#1E7A56" : "#134E3A",
                color: "#FFFFFF",
                fontWeight: 600,
                fontSize: 13.5,
                px: 1.85,
                py: 0.75,
                borderRadius: "8px",
                letterSpacing: "-0.005em",
                "&:hover": { bgcolor: dark ? "#258F66" : "#0E3D2D" },
              }}
            >
              New case
            </Button>
          )}

          <Divider
            orientation="vertical"
            flexItem
            sx={{
              display: { xs: "none", sm: "block" },
              my: 2,
              mx: 0.5,
              borderColor: dark ? "rgba(255,255,255,0.1)" : "#E2DFD7",
            }}
          />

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
                bgcolor: dark ? "#1E2220" : "#FFFFFF",
                color: dark ? "#D6D8D4" : "#3E423E",
                "&:hover": {
                  bgcolor: dark ? "#262B28" : "#F5F4EF",
                  borderColor: dark ? "rgba(255,255,255,0.2)" : "#C9C4B8",
                },
              }}
            >
              {dark ? <LightModeIcon sx={{ fontSize: 19 }} /> : <DarkModeIcon sx={{ fontSize: 19 }} />}
            </IconButton>
          </Tooltip>

          <ButtonBase
            onClick={(e) => setAnchor(e.currentTarget)}
            aria-label="account"
            sx={{
              height: 36,
              pl: 0.65,
              pr: { xs: 0.65, sm: 1.15 },
              borderRadius: "999px",
              border: "1px solid",
              borderColor: dark ? "rgba(255,255,255,0.12)" : "#DDD9D0",
              bgcolor: dark ? "#1E2220" : "#FFFFFF",
              color: dark ? "#F2F1EC" : "#181A17",
              display: "inline-flex",
              alignItems: "center",
              gap: 0.9,
              transition: "background-color 120ms ease, border-color 120ms ease",
              "&:hover": {
                bgcolor: dark ? "#262B28" : "#F5F4EF",
                borderColor: dark ? "rgba(255,255,255,0.2)" : "#C9C4B8",
              },
            }}
          >
            <Avatar
              sx={{
                width: 25,
                height: 25,
                bgcolor: dark ? "#1E7A56" : "#134E3A",
                color: "#FFFFFF",
                fontSize: 11.5,
                fontWeight: 700,
              }}
            >
              {initials}
            </Avatar>
            <Typography
              variant="body2"
              sx={{
                display: { xs: "none", sm: "block" },
                fontWeight: 600,
                fontSize: 13.5,
                lineHeight: 1,
                maxWidth: 160,
                overflow: "hidden",
                textOverflow: "ellipsis",
                whiteSpace: "nowrap",
              }}
            >
              {me.user.display_name}
            </Typography>
            <KeyboardArrowDownIcon
              sx={{
                display: { xs: "none", sm: "block" },
                fontSize: 17,
                color: dark ? "#8E948F" : "#6C706B",
                ml: -0.35,
              }}
            />
          </ButtonBase>

          <Menu
            anchorEl={anchor}
            open={!!anchor}
            onClose={() => setAnchor(null)}
            slotProps={{
              paper: {
                sx: {
                  mt: 1,
                  minWidth: 230,
                  borderRadius: "10px",
                  border: "1px solid",
                  borderColor: dark ? "rgba(255,255,255,0.1)" : "#E2DFD7",
                  bgcolor: dark ? "#1B1E1C" : "#FFFFFF",
                  backgroundImage: "none",
                  boxShadow: dark ? "0 8px 24px rgba(0,0,0,0.45)" : "0 8px 24px rgba(24,24,20,0.09)",
                },
              },
            }}
          >
            <Box sx={{ px: 2, py: 1.25 }}>
              <ListItemText
                primary={me.user.display_name}
                secondary={me.user.username}
                primaryTypographyProps={{ fontWeight: 650, fontSize: 14 }}
                secondaryTypographyProps={{ fontSize: 12.5 }}
              />
              <Box sx={{ display: "flex", gap: 0.5, flexWrap: "wrap", mt: 0.75 }}>
                {me.user.roles.map((r) => (
                  <Chip
                    key={r}
                    size="small"
                    label={me.roles[r] ?? r}
                    sx={{
                      fontSize: 11.5,
                      fontWeight: 600,
                      bgcolor: dark ? "rgba(47, 163, 118, 0.14)" : "#EDF5F1",
                      color: dark ? "#6AD6A8" : "#134E3A",
                    }}
                  />
                ))}
              </Box>
            </Box>
            <Divider sx={{ borderColor: dark ? "rgba(255,255,255,0.08)" : "#EAE7DF" }} />
            <MenuItem
              onClick={signOut}
              sx={{
                py: 1,
                fontSize: 13.5,
                fontWeight: 500,
                color: dark ? "#F4877C" : "#B42318",
              }}
            >
              Sign out
            </MenuItem>
          </Menu>
        </Toolbar>
      </AppBar>
      <Container maxWidth="xl" sx={{ py: 3 }}>{children}</Container>
    </Box>
  );
}

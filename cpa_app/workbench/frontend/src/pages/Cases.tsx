import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link as RouterLink, useNavigate } from "react-router-dom";
import { Alert, Box, Card, InputAdornment, LinearProgress, Link, MenuItem, Stack, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, TableSortLabel, TextField, ToggleButton, ToggleButtonGroup, Typography } from "@mui/material";
import { alpha } from "@mui/material/styles";
import CheckCircleOutlineIcon from "@mui/icons-material/CheckCircleOutline";
import BlockIcon from "@mui/icons-material/Block";
import ScheduleIcon from "@mui/icons-material/Schedule";
import SendOutlinedIcon from "@mui/icons-material/SendOutlined";
import SearchIcon from "@mui/icons-material/Search";
import { api, label, type CaseSummary } from "../api";
import { ago, localDate } from "../words";

const STAGES = ["New", "Preparation", "Human review", "Submission", "Credit review", "Referred", "Post-approval", "Completed", "Declined"];
const columns = [
  ["dealer", "Dealer", "23%"], ["owner", "Owner", "12%"], ["stage", "Stage", "12%"],
  ["readiness", "Readiness", "12%"], ["progress", "Agent progress", "16%"],
  ["waiting", "Waiting on", "16%"], ["opened", "Opened", "9%"],
] as const;
type SortKey = typeof columns[number][0] | "case";
const person = (s: string) => s.split("(")[0].trim();
const sortValue = (c: CaseSummary, k: SortKey) => {
  switch (k) {
    case "stage": return STAGES.indexOf(c.stage);
    case "case": return c.case_id ?? "";
    case "opened": return c.created ?? "";
    case "waiting": return c.waiting_on.join(" ").toLowerCase();
    default: return c[k].toLowerCase();
  }
};

function Readiness({ value }: { value: string }) {
  const [Icon, color] = value === "Blocked" ? [BlockIcon, "error"] as const
    : value === "Submitted" ? [SendOutlinedIcon, "info"] as const
    : value.startsWith("Ready") ? [CheckCircleOutlineIcon, "success"] as const
    : [ScheduleIcon, "action"] as const;
  return (
    <Stack direction="row" alignItems="center" spacing={0.8}>
      <Icon color={color} sx={{ fontSize: 17 }} />
      <Typography variant="body2">{value}</Typography>
    </Stack>
  );
}

function Stage({ value }: { value: string }) {
  const tone = value === "Completed" ? "success" : value === "Declined" ? "error"
    : ["Human review", "Referred"].includes(value) ? "warning" : "info";
  return (
    <Box component="span" sx={theme => ({
      bgcolor: alpha(theme.palette[tone].main, theme.palette.mode === "dark" ? 0.14 : 0.09),
      color: theme.palette[tone][theme.palette.mode === "dark" ? "light" : "dark"],
      ...(tone === "warning" && theme.palette.mode === "light" && { color: "#804400" }),
      display: "inline-block", fontWeight: 650, fontSize: 13, borderRadius: 1, px: 1, py: 0.4,
    })}>{value}</Box>
  );
}

export default function Cases() {
  const q = useQuery({ queryKey: ["cases"], queryFn: api.cases,
    refetchInterval: query => query.state.data?.cases.some(c => ["running", "queued", "waiting"].includes(c.run)) ? 3000 : 12000,
    refetchOnMount: "always", refetchOnWindowFocus: "always", refetchOnReconnect: "always" });
  const me = useQuery({ queryKey: ["me"], queryFn: api.me });
  const nav = useNavigate();
  const [text, setText] = useState("");
  const [stage, setStage] = useState("all");
  const [mine, setMine] = useState(false);
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({ key: "opened", dir: "desc" });
  const myName = person(me.data?.user.display_name ?? "").toLowerCase();
  const rows = useMemo(() => {
    const out = (q.data?.cases ?? []).filter((c) =>
      (stage === "all" || c.stage === stage) && (!mine || (myName && person(c.owner).toLowerCase() === myName)) &&
      [c.case_id, c.dealer, c.owner, ...c.types, ...c.waiting_on].join(" ").toLowerCase().includes(text.trim().toLowerCase()));
    const sign = sort.dir === "asc" ? 1 : -1;
    return out.sort((a, b) => {
      const x = sortValue(a, sort.key), y = sortValue(b, sort.key);
      return (x < y ? -1 : x > y ? 1 : 0) * sign;
    });
  }, [q.data, stage, text, mine, myName, sort]);
  const sortLabel = (key: SortKey, title: string) => (
    <TableSortLabel active={sort.key === key} direction={sort.key === key ? sort.dir : "asc"}
      sx={{ "& .MuiTableSortLabel-icon": { fontSize: 15, mx: 0.25 } }}
      onClick={() => setSort(s => ({ key, dir: s.key === key && s.dir === "asc" ? "desc" : "asc" }))}>{title}</TableSortLabel>
  );

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1.5} alignItems={{ md: "center" }}>
        <Typography component="h1" variant="h5" sx={{ flex: 1 }}>Cases
          <Typography component="span" variant="body2" color="text.secondary" sx={{ ml: 1 }}>
            {q.data && (rows.length === q.data.cases.length ? rows.length : `${rows.length} of ${q.data.cases.length}`)}
          </Typography>
        </Typography>
        <TextField size="small" placeholder="Dealer, case ID or person" value={text} onChange={e => setText(e.target.value)}
          sx={{ width: { md: 275 } }} slotProps={{ htmlInput: { "aria-label": "Search cases" },
            input: { startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> } }} />
        <Stack direction="row" spacing={1} useFlexGap flexWrap="wrap">
          <ToggleButtonGroup size="small" exclusive value={mine ? "mine" : "all"} onChange={(_, v) => v && setMine(v === "mine")}
            sx={{ "& button": { textTransform: "none", px: 1.5 } }}>
            <ToggleButton value="all">All cases</ToggleButton><ToggleButton value="mine">My cases</ToggleButton>
          </ToggleButtonGroup>
          <TextField select label="Stage" size="small" value={stage} onChange={e => setStage(e.target.value)} sx={{ minWidth: 145, flex: 1 }}>
            <MenuItem value="all">All stages</MenuItem>
            {STAGES.map(s => <MenuItem key={s} value={s}>{s}</MenuItem>)}
          </TextField>
          <TextField select size="small" label="Sort by" value={sort.key}
            sx={{ display: { lg: "none" }, minWidth: 125, flex: 1 }}
            onChange={e => setSort({ key: e.target.value as SortKey, dir: e.target.value === "opened" ? "desc" : "asc" })}>
            {columns.map(([key, title]) => <MenuItem key={key} value={key}>{title}</MenuItem>)}
            <MenuItem value="case">Case ID</MenuItem>
          </TextField>
          <ToggleButtonGroup size="small" exclusive value={sort.dir} sx={{ display: { lg: "none" } }}
            onChange={(_, dir) => dir && setSort({ ...sort, dir })} aria-label="Sort direction">
            <ToggleButton value="asc" aria-label="Ascending">&uarr;</ToggleButton>
            <ToggleButton value="desc" aria-label="Descending">&darr;</ToggleButton>
          </ToggleButtonGroup>
        </Stack>
      </Stack>
      {q.isError && <Alert severity="error">{q.data && "Showing the last available update. "}{String(q.error)}</Alert>}
      {q.isLoading && <LinearProgress />}
      <Card sx={{ bgcolor: { xs: "transparent", lg: "background.paper" }, borderWidth: { xs: 0, lg: 1 } }}>
        <TableContainer>
          <Table size="small" aria-label="Cases" sx={theme => ({
            tableLayout: "fixed",
            "& .MuiTableCell-root": { px: 1.5, py: 1.75, overflowWrap: "anywhere" },
            "& .MuiTableCell-head": { bgcolor: "action.hover", textTransform: "none", letterSpacing: 0, fontSize: 13, py: 1.25 },
            "& tbody tr:last-child td": { borderBottom: 0 },
            [theme.breakpoints.down("lg")]: {
              "&, & tbody": { display: "block" }, "& thead": { display: "none" },
              "& tbody tr": { display: "grid", gridTemplateColumns: { xs: "repeat(2, minmax(0, 1fr))", sm: "repeat(3, minmax(0, 1fr))" },
                p: 2, gap: 1.5, mb: 1.5, bgcolor: "background.paper", border: 1, borderColor: "divider", borderRadius: 1 },
              "& tbody .MuiTableCell-root": { display: "block", p: 0, border: 0 },
              "& td:first-of-type": { gridColumn: "1 / -1" },
              "& td[data-heading]::before": { content: "attr(data-heading)", display: "block", fontSize: 12, fontWeight: 600,
                color: "text.secondary", mb: 0.5 },
            },
          })}>
            <TableHead><TableRow>
              {columns.map(([key, title, width]) => (
                <TableCell key={key} sx={{ width }} sortDirection={sort.key === key ? sort.dir : false}>
                  {sortLabel(key, title)}{key === "dealer" && <> / {sortLabel("case", "Case")}</>}
                </TableCell>
              ))}
            </TableRow></TableHead>
            <TableBody>
              {rows.map(c => (
                <TableRow key={c.sid} hover sx={{ cursor: "pointer" }} onClick={() => nav(`/cases/${c.sid}`)}>
                  <TableCell>
                    <Link component={RouterLink} to={`/cases/${c.sid}`} onClick={e => e.stopPropagation()}
                      sx={{ fontSize: 16, fontWeight: 650, lineHeight: 1.3 }} underline="hover">
                      {c.dealer || "Dealer pending"}
                    </Link>
                    <Typography variant="body2" sx={{ mt: 0.3, fontSize: 13 }}>{c.case_id ?? "Not registered yet"}</Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ fontSize: 13 }}>{c.types.map(label).join(", ")}</Typography>
                  </TableCell>
                  <TableCell data-heading="Owner">{person(c.owner) || "Unassigned"}</TableCell>
                  <TableCell data-heading="Stage"><Stage value={c.stage} /></TableCell>
                  <TableCell data-heading="Readiness"><Readiness value={c.readiness} /></TableCell>
                  <TableCell data-heading="Agent progress">{c.progress}</TableCell>
                  <TableCell data-heading="Waiting on">
                    {c.waiting_on.length ? <Stack spacing={0.3}>{c.waiting_on.map(name =>
                      <Typography key={name} variant="body2">{name}</Typography>)}</Stack> : "—"}
                  </TableCell>
                  <TableCell data-heading="Opened">
                    <Typography variant="body2">{ago(c.created) || "—"}</Typography>
                    <Typography variant="caption" color="text.secondary">{localDate(c.created)}</Typography>
                  </TableCell>
                </TableRow>
              ))}
              {!q.isLoading && !rows.length && !q.isError && (
                <TableRow><TableCell colSpan={columns.length}><Box sx={{ py: 3, textAlign: "center", color: "text.secondary" }}>
                  {mine ? "You don't own any cases that match." : "No cases match."}</Box></TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Card>
    </Stack>
  );
}

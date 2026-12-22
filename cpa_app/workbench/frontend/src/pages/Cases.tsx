import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Alert, Box, Card, Chip, InputAdornment, LinearProgress, Stack, Table, TableBody, TableCell, TableContainer,
  TableHead, TableRow, TableSortLabel, TextField, ToggleButton, ToggleButtonGroup, Typography } from "@mui/material";
import SearchIcon from "@mui/icons-material/Search";
import { api, label, type CaseSummary } from "../api";
import { GateChip, RunChip } from "../components/bits";
import { ago, localDate, plain } from "../words";

const STAGES = ["all", "new", "preparing", "awaiting people", "with Credit", "post-approval"];
type SortKey = "case" | "dealer" | "owner" | "stage" | "opened" | "waiting";
const STAGE_ORDER = STAGES.slice(1);

/** "Jane Smith (Account Manager)" and "jane smith" are the same person. */
const person = (s: string | null | undefined) => (s ?? "").split("(")[0].trim().toLowerCase();

const sortValue = (c: CaseSummary, k: SortKey): string | number =>
  k === "case" ? c.case_id ?? "" : k === "dealer" ? c.dealer.toLowerCase() : k === "owner" ? c.owner.toLowerCase()
    : k === "stage" ? STAGE_ORDER.indexOf(c.stage) : k === "waiting" ? c.waiting.length : c.created ?? "";

export default function Cases() {
  const q = useQuery({ queryKey: ["cases"], queryFn: api.cases, refetchInterval: 15_000 });
  const me = useQuery({ queryKey: ["me"], queryFn: api.me });
  const nav = useNavigate();
  const [text, setText] = useState("");
  const [stage, setStage] = useState("all");
  const [mine, setMine] = useState(false);
  const [sort, setSort] = useState<{ key: SortKey; dir: "asc" | "desc" }>({ key: "opened", dir: "desc" });
  const myName = person(me.data?.user.display_name);
  const rows = useMemo(() => {
    const out = (q.data?.cases ?? []).filter((c) =>
      (stage === "all" || c.stage === stage) && (!mine || person(c.owner) === myName) &&
      `${c.case_id} ${c.dealer} ${c.owner}`.toLowerCase().includes(text.toLowerCase()));
    const sign = sort.dir === "asc" ? 1 : -1;
    return [...out].sort((a, b) => {
      const x = sortValue(a, sort.key), y = sortValue(b, sort.key);
      return (x < y ? -1 : x > y ? 1 : 0) * sign;
    });
  }, [q.data, stage, text, mine, myName, sort]);
  const head = (key: SortKey, text: string) => (
    <TableCell sortDirection={sort.key === key ? sort.dir : false}>
      <TableSortLabel active={sort.key === key} direction={sort.key === key ? sort.dir : "asc"}
        onClick={() => setSort((s) => ({ key, dir: s.key === key && s.dir === "asc" ? "desc" : "asc" }))}>{text}</TableSortLabel>
    </TableCell>
  );

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={2} alignItems={{ md: "center" }} justifyContent="space-between">
        <Typography variant="h5">Cases</Typography>
        <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} flexWrap="wrap" useFlexGap>
          <TextField size="small" placeholder="Search case, dealer, owner" value={text} onChange={(e) => setText(e.target.value)}
            InputProps={{ startAdornment: <InputAdornment position="start"><SearchIcon fontSize="small" /></InputAdornment> }} />
          <ToggleButtonGroup size="small" exclusive value={mine ? "mine" : "all"} onChange={(_, v) => v && setMine(v === "mine")}>
            <ToggleButton value="all">All cases</ToggleButton>
            <ToggleButton value="mine">My cases</ToggleButton>
          </ToggleButtonGroup>
          <ToggleButtonGroup size="small" exclusive value={stage} onChange={(_, v) => v && setStage(v)}>
            {STAGES.map((s) => <ToggleButton key={s} value={s}>{label(s)}</ToggleButton>)}
          </ToggleButtonGroup>
        </Stack>
      </Stack>
      {q.isError && <Alert severity="error">{String(q.error)}</Alert>}
      <Card>
        {q.isFetching && <LinearProgress />}
        <TableContainer>
          <Table size="small">
            <TableHead><TableRow>
              {head("case", "Case")}{head("dealer", "Dealer")}{head("owner", "Owner")}{head("stage", "Stage")}
              <TableCell>Ready to submit?</TableCell><TableCell>Agents</TableCell>{head("opened", "Opened")}{head("waiting", "Waiting on")}
            </TableRow></TableHead>
            <TableBody>
              {rows.map((c) => (
                <TableRow key={c.sid} hover sx={{ cursor: "pointer" }} onClick={() => nav(`/cases/${c.sid}`)}>
                  <TableCell><Typography variant="body2" fontWeight={600}>{c.case_id ?? "Not registered yet"}</Typography>
                    <Typography variant="caption" color="text.secondary">{c.types.map(label).join(", ")}</Typography></TableCell>
                  <TableCell>{c.dealer}</TableCell>
                  <TableCell>{c.owner}</TableCell>
                  <TableCell><Chip size="small" label={label(c.stage)} /></TableCell>
                  <TableCell><GateChip gate={c.gate} /></TableCell>
                  <TableCell><RunChip state={c.run} /></TableCell>
                  <TableCell><Typography variant="body2">{ago(c.created)}</Typography>
                    <Typography variant="caption" color="text.secondary">{localDate(c.created)}</Typography></TableCell>
                  <TableCell>
                    {c.waiting.slice(0, 2).map((w, i) => (
                      <Typography key={i} variant="caption" display="block">
                        <b>{me.data?.roles[w.role] ?? label(w.role)}</b>: {plain(w.item)}</Typography>))}
                    {c.waiting.length > 2 && <Typography variant="caption" color="text.secondary">and {c.waiting.length - 2} more</Typography>}
                  </TableCell>
                </TableRow>
              ))}
              {!q.isLoading && rows.length === 0 && (
                <TableRow><TableCell colSpan={8}><Box sx={{ py: 3, textAlign: "center", color: "text.secondary" }}>
                  {mine ? "You don't own any cases that match." : "No cases match."}</Box></TableCell></TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Card>
    </Stack>
  );
}

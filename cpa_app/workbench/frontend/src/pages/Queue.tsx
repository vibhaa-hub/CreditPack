import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { Alert, Box, Card, CardHeader, Chip, List, ListItemButton, ListItemIcon, ListItemText, Stack, Typography } from "@mui/material";
import TaskAltIcon from "@mui/icons-material/TaskAlt";
import AssignmentLateIcon from "@mui/icons-material/AssignmentLate";
import { api, label, type QueueItem } from "../api";
import { TAB_LABELS } from "../components/tabs";
import { ago, plain } from "../words";

export default function Queue() {
  const q = useQuery({ queryKey: ["queue"], queryFn: api.queue, refetchInterval: 15_000 });
  const me = useQuery({ queryKey: ["me"], queryFn: api.me });
  const nav = useNavigate();
  const items = q.data?.items ?? [];
  // one card per case, oldest case first: the longest-waiting work comes first
  const cases = new Map<string, QueueItem[]>();
  for (const i of items) cases.set(i.sid, [...(cases.get(i.sid) ?? []), i]);
  const groups = [...cases.values()].sort((a, b) => (a[0].created ?? "").localeCompare(b[0].created ?? ""));
  return (
    <Stack spacing={2}>
      <Typography variant="h5">My queue</Typography>
      <Typography color="text.secondary" variant="body2">
        Everything waiting on your roles, grouped by case, oldest case first. Select an item to go straight to it.
      </Typography>
      {q.isError && <Alert severity="error">{String(q.error)}</Alert>}
      {items.length === 0 && !q.isLoading ? (
        <Card>
          <Stack alignItems="center" spacing={1} sx={{ py: 6, color: "text.secondary" }}>
            <TaskAltIcon color="success" fontSize="large" /><Typography>Nothing is waiting on you.</Typography>
          </Stack>
        </Card>
      ) : groups.map((g) => (
        <Card key={g[0].sid}>
          <CardHeader sx={{ pb: 0 }} titleTypographyProps={{ variant: "subtitle1", fontWeight: 600 }}
            title={`${g[0].case_id ?? "New case"} · ${g[0].dealer}`}
            subheader={<Box component="span">{label(g[0].stage)}{g[0].created ? ` · opened ${ago(g[0].created)}` : ""} · {g.length} item{g.length === 1 ? "" : "s"}</Box>} />
          <List disablePadding>
            {g.map((i, n) => (
              <ListItemButton key={n} divider={n < g.length - 1} onClick={() => nav(`/cases/${i.sid}/${i.tab}`)}>
                <ListItemIcon><AssignmentLateIcon color="warning" /></ListItemIcon>
                <ListItemText primary={plain(i.item)} secondary={`In ${TAB_LABELS[i.tab] ?? label(i.tab)}`} />
                <Chip size="small" label={me.data?.roles[i.role] ?? label(i.role)} />
              </ListItemButton>
            ))}
          </List>
        </Card>
      ))}
    </Stack>
  );
}

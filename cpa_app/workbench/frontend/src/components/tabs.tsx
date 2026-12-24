import { useRef, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Card, CardContent, Chip, FormControlLabel, Grid2 as Grid,
  LinearProgress, Link, List, ListItem, ListItemIcon, ListItemText, Stack, Switch, Table, TableBody, TableCell,
  TableContainer, TableHead, TableRow, TextField, Typography, useTheme
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorIcon from "@mui/icons-material/Error";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import RadioButtonUncheckedIcon from "@mui/icons-material/RadioButtonUnchecked";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import ArrowForwardIcon from "@mui/icons-material/ArrowForward";
import { api, docUrl, fmtMoney, label, packUrl, type CaseDetail, type Gap, type Party } from "../api";
import { financialPrompt, financialText, qualityMessage } from "../financialPrompt";
import { useAct, useMe } from "../hooks";
import { useNotify } from "../notify";
import { exceptionable, gapRoles, gapTab, GATE, nice, plain, ruleName } from "../words";
import ActionDialog, { docOptions, today } from "./ActionDialog";
import { DocLink, Empty, KV, Locked, Section, StatusChip, statusTone } from "./bits";
import DiscrepancyDialog from "./DiscrepancyDialog";
import { EvidenceSources, isSafeHttpUrl } from "./EvidenceSources";

type P = { d: CaseDetail };
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

/** The page names the tabs by these keys; the server's "waiting" items point at them too. */
export const TAB_LABELS: Record<string, string> = {
  gate: "Readiness", documents: "Documents", evidence: "Entity & registry", checks: "Checks", analysis: "Financials",
  narrative: "Narrative", request: "Request & pricing", submission: "Submission", credit: "Credit", handoffs: "Handoffs",
  audit: "Audit",
};

/** A button that goes to another tab of this case. */
function GoTo({ sid, tab, children }: { sid: string; tab: string; children?: ReactNode }) {
  const nav = useNavigate();
  return (
    <Button
      size="small"
      endIcon={<ArrowForwardIcon />}
      onClick={() => nav(`/cases/${sid}/${tab}`)}
      sx={{ whiteSpace: "normal", textAlign: "right", lineHeight: 1.25, px: 0.75 }}
    >
      {children ?? TAB_LABELS[tab] ?? label(tab)}
    </Button>
  );
}

/** Upload is offered inside dialogs only to people who may upload. */
const uploadSid = (d: CaseDetail) => (d.permissions.upload_document?.allowed ? d.sid : undefined);

// ---------------------------------------------------------------- Progress
type Step = { label: string; done: boolean; detail?: string; tab: string; problem?: boolean };

/** What is done and what is still pending, from the case's own records. Rows appear only when they apply. */
export function progressSteps(d: CaseDetail): Step[] {
  const st = d.state, g = d.gate, out: Step[] = [];
  const count = (xs: Any[] | undefined, ok: (x: Any) => boolean) => [(xs ?? []).filter(ok).length, (xs ?? []).length];
  const running = d.status.workflow === "preparation" && ["running", "waiting"].includes(d.status.state);
  out.push({
    label: "Preparation by the agents", done: !!st.gate_status, tab: "gate",
    detail: running ? "running now" : st.gate_status ? undefined : "not run yet"
  });
  if (!st.gate_status) return out;

  const reg = g?.check_register ?? [];
  if (reg.length) {
    const [c, n] = count(reg, (x) => x.status === "complete");
    out.push({
      label: "Mandatory checks complete", done: c === n, detail: `${c} of ${n}`, tab: "checks",
      problem: reg.some((x) => x.status === "hold")
    });
  }
  const hits = (st.hits_open ?? []).length, disp = (st.hit_dispositions ?? []).length;
  if (hits || disp) out.push({
    label: "Screening matches reviewed", done: hits === 0, tab: "checks",
    detail: hits ? `${hits} waiting for review` : `${disp} reviewed`
  });
  const cra = d.human_tasks?.find(task => task.action === "record_cra");
  if (cra) out.push({
    label: "Customer risk assessment", done: !["pending", "blocked"].includes(cra.status),
    detail: cra.status === "excepted" ? "Exception approved" : nice(cra.status), tab: "checks"
  });
  if (st.registry_record?.status === "unavailable") out.push({
    label: "Manual registry verification recorded",
    done: !!st.registry_verification, tab: "evidence",
    problem: st.registry_verification?.outcome === "differences found",
    detail: st.registry_verification ? st.registry_verification.outcome : "Companies House was unavailable"
  });
  if ((st.registry_discrepancies ?? []).length) {
    const [c, n] = count(st.registry_discrepancies, (x) => !!x.resolved_by);
    out.push({ label: "Companies House differences resolved", done: c === n, detail: `${c} of ${n}`, tab: "evidence" });
  }
  if ((st.possible_duplicates ?? []).length) {
    const [c, n] = count(st.possible_duplicates, (x) => !!x.resolved_by);
    out.push({ label: "Possible duplicate parties decided", done: c === n, detail: `${c} of ${n}`, tab: "evidence" });
  }
  const recon = (d.reconciliation ?? []).filter((r) => r.severity === "BLOCK");
  if (recon.length) {
    const [c, n] = count(recon, (r) => !!r.explained);
    out.push({ label: "Financial checks reviewed", done: c === n, detail: `${c} of ${n}`, tab: "analysis" });
  }
  const secs = Object.values(st.sections ?? {}) as Any[];
  if (secs.length) {
    const [c, n] = count(secs, (s) => !!s.reviewed);
    out.push({ label: "Narrative sections accepted", done: c === n, detail: `${c} of ${n}`, tab: "narrative" });
  }
  const request = st.applicability?.activities?.request?.decision;
  out.push(["CONFIRM", "CONFIRMED"].includes(request)
    ? { label: "Unchanged lending and pricing confirmed", done: request === "CONFIRMED", tab: "request" }
    : st.lending_request
      ? { label: "Pricing and terms authorised", done: !!st.pricing_authorised_by, tab: "request" }
      : { label: "Lending request recorded", done: false, tab: "request" });
  if (g) out.push({
    label: "Readiness check passed", done: g.submission_may_be_authorised || !!st.submitted, tab: "gate",
    detail: g.gaps.length ? `${g.gaps.length} blocking item${g.gaps.length === 1 ? "" : "s"}` : undefined
  });
  out.push({ label: "Submission authorised by the case owner", done: !!st.submission_authorised_by, tab: "submission" });
  out.push({
    label: "Pack sent to Credit", done: !!st.submitted, tab: "submission",
    detail: st.submitted ? `version ${st.submitted.pack_version}` : undefined
  });
  if (st.submitted) out.push({
    label: "Credit decision recorded", done: !!st.credit_outcome, tab: "credit",
    detail: st.credit_outcome ?? (d.queries.some((q) => q.status !== "resolved") ? "open query from Credit" : undefined),
    problem: st.credit_outcome === "declined"
  });
  if (["approved", "approved with conditions"].includes(st.credit_outcome)) {
    const [hc, hn] = count(st.handoffs, (h) => ["complete", "closed"].includes(h.status));
    out.push({
      label: "Post-approval handoffs complete", done: hn > 0 && hc === hn, tab: "handoffs",
      detail: hn ? `${hc} of ${hn}` : "not started"
    });
    if ((st.conditions_status ?? []).length) {
      const [c, n] = count(st.conditions_status, (x) => x.status === "satisfied");
      out.push({ label: "Conditions of approval satisfied", done: c === n, detail: `${c} of ${n}`, tab: "handoffs" });
    }
  }
  return out;
}

function Progress({ d }: P) {
  const steps = progressSteps(d);
  const done = steps.filter((s) => s.done).length;
  const nav = useNavigate();
  return (
    <Section title="Progress" sub={`${done} of ${steps.length} steps done`}>
      <LinearProgress variant="determinate" value={steps.length ? (100 * done) / steps.length : 0}
        sx={{ height: 8, borderRadius: 4, mb: 1 }} color={done === steps.length ? "success" : "primary"} />
      <List dense disablePadding>
        {steps.map((s) => (
          <ListItem key={s.label} disableGutters secondaryAction={!s.done && s.tab !== "gate" && (
            <Button size="small" onClick={() => nav(`/cases/${d.sid}/${s.tab}`)}>Open</Button>)}>
            <ListItemIcon sx={{ minWidth: 32 }}>
              {s.done ? <CheckCircleIcon color={s.problem ? "warning" : "success"} fontSize="small" />
                : s.problem ? <ErrorIcon color="error" fontSize="small" /> : <RadioButtonUncheckedIcon color="disabled" fontSize="small" />}
            </ListItemIcon>
            <ListItemText primary={s.label} secondary={s.detail}
              primaryTypographyProps={{ color: s.done ? "text.secondary" : "text.primary", variant: "body2" }} />
          </ListItem>
        ))}
      </List>
    </Section>
  );
}

// ---------------------------------------------------------------- Readiness (gate)
export function GateTab({ d }: P) {
  const act = useAct(d.sid);
  const me = useMe();
  const g = d.gate;
  const tone = g?.result === "PASS" ? "success.main" : g?.result === "ADVISORY" ? "warning.main" : "error.main";
  const canExcept = (g?.gaps ?? []).filter(exceptionable);
  const pricing = d.human_tasks?.find(t => t.group === "pricing");
  const financialItems = new Map((d.reconciliation ?? []).map(item => [item.key, item]));
  const byRule = new Map<string, Gap[]>();
  for (const x of g?.gaps ?? []) byRule.set(x.rule, [...(byRule.get(x.rule) ?? []), x]);
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, lg: 8 }}>
        <Section title={g ? <>Ready to submit? <Box component="span" color={tone}>{GATE[g.result] ?? g.result}</Box></> : "Ready to submit?"}
          sub={g ? `${g.mandatory_items.complete} of ${g.mandatory_items.applicable} required items done` : undefined}>
          {!g ? <Empty>The readiness check runs once the agents have worked out what this case needs. Run preparation to start.</Empty> : (
            <Stack spacing={2}>
              <Box>
                <Stack direction="row" justifyContent="space-between"><Typography variant="body2">Pack completeness</Typography>
                  <Typography variant="body2" fontWeight={600}>{g.completeness.display}</Typography></Stack>
                <LinearProgress variant="determinate" value={Math.min(100, g.completeness.value ?? 0)}
                  color={g.result === "BLOCK" ? "error" : "success"} sx={{ height: 8, borderRadius: 4, mt: 0.5 }} />
              </Box>
              {g.gaps.length === 0 ? <Alert severity="success">Nothing is blocking submission.</Alert> : (
                [...byRule.entries()].map(([rule, gaps]) => (
                  <Box key={rule}>
                    <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 0.5 }}>
                      <StatusChip tone="error" label={rule === "R5" ? "Financial checks" : ruleName(rule)} />
                      <Typography variant="caption" color="text.secondary">{gaps.length} item{gaps.length === 1 ? "" : "s"}</Typography>
                    </Stack>
                    <TableContainer sx={{ border: 1, borderColor: "divider", borderRadius: 1.5, overflowX: "hidden" }}>
                      <Table size="small" sx={{ width: "100%", tableLayout: "fixed" }}>
                        <colgroup>
                          <col style={{ width: "41%" }} />
                          <col style={{ width: "39%" }} />
                          <col style={{ width: "20%" }} />
                        </colgroup>
                        <TableHead>
                          <TableRow sx={{ bgcolor: "action.hover" }}>
                            <TableCell sx={{ fontWeight: 600, py: 1, px: 1.25 }}>What&apos;s blocking</TableCell>
                            <TableCell sx={{ fontWeight: 600, py: 1, px: 1.25 }}>What to do</TableCell>
                            <TableCell align="right" sx={{ fontWeight: 600, py: 1, px: 1.25 }} />
                          </TableRow>
                        </TableHead>
                        <TableBody>
                          {gaps.map((x, i) => {
                            const review = financialItems.get(x.item ?? "")?.review;
                            const terms = ["lending_request", "pricing_authorised_by"].includes(x.requirement ?? "") ? pricing : undefined;
                            const roles = terms ? (terms.blocked_by?.length ? terms.blocked_by : terms.roles)
                              .map(label => ({ label, color: "primary" as const })) : gapRoles(x);
                            const tab = terms?.tab ?? gapTab(x);
                            return (
                              <TableRow key={i} hover sx={{ "& > td": { verticalAlign: "top", py: 1.1, px: 1.25 } }}>
                                <TableCell sx={{ wordBreak: "break-word", lineHeight: 1.4 }}>{plain(review?.detail ?? review?.title ?? x.reason)}</TableCell>
                                <TableCell sx={{ wordBreak: "break-word", lineHeight: 1.4 }}>
                                  <Stack spacing={0.75}>
                                    <Typography variant="body2" color="text.secondary" sx={{ lineHeight: 1.4 }}>
                                      {plain(terms?.item ?? review?.action ?? x.action)}
                                    </Typography>
                                    <Stack direction="row" spacing={0.6} flexWrap="wrap" useFlexGap>
                                      {roles.map((role) => (
                                        <Chip
                                          key={role.label}
                                          size="small"
                                          variant="outlined"
                                          color={role.color}
                                          label={role.label}
                                          sx={{
                                            height: "auto",
                                            py: 0.25,
                                            fontSize: 11,
                                            fontWeight: 500,
                                            "& .MuiChip-label": { whiteSpace: "normal", overflow: "visible", textOverflow: "clip" },
                                          }}
                                        />
                                      ))}
                                    </Stack>
                                  </Stack>
                                </TableCell>
                                <TableCell align="right">
                                  <GoTo sid={d.sid} tab={tab}>Fix in {TAB_LABELS[tab]}</GoTo>
                                </TableCell>
                              </TableRow>
                            );
                          })}
                        </TableBody>
                      </Table>
                    </TableContainer>
                  </Box>)))}
              {g.advisories.length > 0 && (
                <Accordion disableGutters variant="outlined">
                  <AccordionSummary expandIcon={<ExpandMoreIcon />}><WarningAmberIcon color="warning" sx={{ mr: 1 }} />
                    {g.advisories.length} note{g.advisories.length === 1 ? "" : "s"} for information (they don't stop submission)</AccordionSummary>
                  <AccordionDetails><List dense>{g.advisories.map((a, i) => {
                    const item = financialItems.get(a.item ?? "");
                    const summary = item?.review?.detail ?? item?.review?.title;
                    const note = item?.explained && summary
                      ? `Explained by ${item.explained.by} - ${summary}`
                      : item?.severity === "ADVISORY" ? financialPrompt(item).detail : a.reason;
                    return <ListItem key={i}><ListItemText primary={plain(note)}
                      secondary={item || a.action === "none" ? undefined : plain(a.action)} /></ListItem>;
                  })}</List></AccordionDetails>
                </Accordion>)}
            </Stack>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, lg: 4 }}>
        <Progress d={d} />
        {d.state.applicability && (() => {
          const app = d.state.applicability;
          const reg = app.registry;
          const hasOpenHits = (d.state.hits_open ?? []).length > 0;
          const srcCase = app.source?.case_id || app.held_source || reg?.source || "";

          const LABELS: Record<string, string> = {
            entity: "Entity",
            parties: "Parties",
            checks: "Checks",
            cra: "CRA",
            media: "Adverse media",
            financial: "Financials",
            security: "Security",
            request: "Request & terms",
          };

          const describe = (key: string, item: Any): { chip: string; tone: "success" | "info" | "warning" | "default"; sub?: string } => {
            if (item.decision === "NOT_APPLICABLE") {
              return { chip: "Not needed", tone: "default", sub: "Not required for this case type" };
            }
            if ((key === "entity" || key === "parties") && item.marker === "C" && reg?.source && !reg.invalid) {
              if (reg.action === "REUSE") {
                return { chip: "Reused", tone: "success", sub: `From ${reg.source} · Companies House skipped` };
              }
              if (reg.action === "TARGETED") {
                return key === "entity"
                  ? { chip: "Reused", tone: "success", sub: `Company profile reused from ${reg.source}` }
                  : { chip: "Targeted refresh", tone: "info", sub: `Refreshed ${(reg.scopes ?? []).join(", ") || "officers"} only` };
              }
            }
            if (String(item.reason || "").startsWith("paused:")) {
              return {
                chip: hasOpenHits ? "Paused (open hit)" : "Paused",
                tone: "warning",
                sub: hasOpenHits
                  ? `Waiting on open screening hit in Checks${srcCase ? ` · will use ${srcCase}` : ""}`
                  : plain(String(item.reason).replace(/^paused:\s*/i, "")),
              };
            }
            if (item.decision === "REUSE") {
              const detail = key === "checks" && item.reason ? `${item.reason}` : srcCase ? `From ${srcCase}` : "Prior approved evidence";
              return { chip: "Reused", tone: "success", sub: item.date ? `${detail} · ${item.date}` : detail };
            }
            if (item.decision === "PARTIAL_REFRESH") {
              return { chip: "Partial reuse", tone: "info", sub: item.reason || "Some prior checks reused; remainder fresh" };
            }
            if (item.decision === "CONFIRMED") {
              return { chip: "Confirmed", tone: "success", sub: srcCase ? `Unchanged terms from ${srcCase}` : "Unchanged terms confirmed" };
            }
            if (item.decision === "CONFIRM") {
              return { chip: "Confirm terms", tone: "warning", sub: srcCase ? `Owner to confirm terms from ${srcCase}` : "Owner review needed" };
            }
            if (item.decision === "REFRESH") {
              return { chip: "New check", tone: "warning", sub: "Prior evidence expired or insufficient" };
            }
            return {
              chip: "New check",
              tone: "default",
              sub: item.marker === "R" ? "Required fresh for this case type" : "Fresh evidence needed",
            };
          };

          return <Section
            title="DT-1 requirements"
            sub={app.source ? `Using approved history from ${app.source.case_id} (approved ${app.source.approved})` : undefined}
          >
            <Stack spacing={1.25}>
              {hasOpenHits && (app.source || app.held_source) && (
                <Alert
                  severity="warning"
                  action={<GoTo sid={d.sid} tab="checks">Review hit</GoTo>}
                >
                  Open screening hit in <b>Checks</b> is pausing downstream steps until dispositioned.
                </Alert>
              )}
              {!app.source && app.held_source && !hasOpenHits && (
                <Alert severity="warning">
                  Approved history (<b>{app.held_source}</b>) is paused: {reg?.invalid || "unresolved items need attention"}.
                </Alert>
              )}
              {d.state.registration_resolution && (
                <Alert severity={d.state.registered_number ? "info" : "warning"}>
                  Company identification · {d.state.registration_resolution} {d.state.registered_number}
                </Alert>
              )}
              <Stack divider={<Box sx={{ borderBottom: 1, borderColor: "divider" }} />} spacing={0.9}>
                {Object.entries(app.activities).map(([key, item]: [string, Any]) => {
                  const info = describe(key, item);
                  return (
                    <Stack key={key} direction="row" justifyContent="space-between" alignItems="center" spacing={1} sx={{ py: 0.4 }}>
                      <Box sx={{ minWidth: 0 }}>
                        <Typography variant="body2" fontWeight={600}>{LABELS[key] ?? label(key)}</Typography>
                        {info.sub && (
                          <Typography variant="caption" color="text.secondary" display="block" sx={{ lineHeight: 1.3 }}>
                            {info.sub}
                          </Typography>
                        )}
                      </Box>
                      <StatusChip tone={info.tone} label={info.chip} />
                    </Stack>
                  );
                })}
              </Stack>
              <Box sx={{ display: "flex", justifyContent: "flex-end", pt: 0.25 }}>
                <GoTo sid={d.sid} tab="checks">View all checks in Checks tab</GoTo>
              </Box>
            </Stack>
          </Section>;
        })()}
        <Section title="Waiting on people">
          {d.waiting.length === 0 ? <Empty>Nothing.</Empty> : (
            <List dense disablePadding>{d.waiting.map((w, i) => (
              <ListItem key={i} disableGutters secondaryAction={<GoTo sid={d.sid} tab={w.tab}>Open</GoTo>}>
                <ListItemText primary={plain(w.item)} secondary={w.roles?.join(" or ") ?? me.data?.roles[w.role] ?? label(w.role)} sx={{ pr: 9 }} />
              </ListItem>))}</List>)}
        </Section>
        {g && (canExcept.length > 0 || d.permissions.authorise_exception?.allowed) && (
          <Section title="Authorised exception" sub="Lets the case go ahead on one blocking item, with a named approver and a reason">
            {canExcept.length === 0 ? <Empty>Nothing on this case can take an exception right now.</Empty> : (
              <ActionDialog button="Record an exception" title="Authorised exception" submitLabel="Record exception" variant="outlined"
                perm={d.permissions.authorise_exception}
                fields={[{
                  name: "target", label: "Blocking item", required: true,
                  options: canExcept.map((x) => ({ value: `${x.rule}\u0001${x.item}`, label: `${ruleName(x.rule)}: ${plain(x.reason)}` }))
                },
                { name: "reason", label: "Reason", required: true, multiline: true }]}
                onSubmit={(v) => {
                  const [rule, item] = v.target.split("\u0001");
                  return act.mutateAsync({ action: "authorise_exception", body: { rule, item, reason: v.reason } });
                }}>
                <Typography variant="body2" color="text.secondary">
                  Only items that policy allows an exception for are listed. The exception is recorded with your name and shown in the audit trail.
                </Typography>
              </ActionDialog>)}
          </Section>)}
      </Grid>
    </Grid>
  );
}

// ---------------------------------------------------------------- Documents
export function DocumentsTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  const qc = useQueryClient();
  const { ok, fail } = useNotify();
  const input = useRef<HTMLInputElement>(null);
  const docs: Any[] = st.documents ?? [];
  const docById = (id?: string) => docs.find((x) => x.doc_id === id);
  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    const f = new FormData();
    Array.from(files).forEach((x) => f.append("files", x));
    try { ok((await api.upload(d.sid, f)).message); qc.invalidateQueries({ queryKey: ["case", d.sid] }); } catch (e) { fail(e); }
    if (input.current) input.current.value = "";
  };
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Dealer's request"><Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{d.request_text}</Typography></Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Documents" sub="Select a document to open it"
          action={p.upload_document?.allowed ? (<>
            <Button size="small" onClick={() => input.current?.click()}>Upload</Button>
            <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.xlsx,.csv,.txt,.eml,.png,.jpg,.jpeg,.tif,.tiff,.html,.htm,.xhtml"
              onChange={(e) => upload(e.target.files)} /></>) : <Locked button="Upload" perm={p.upload_document} />}>
          {docs.length === 0 ? <Empty>No documents.</Empty> : (
            <List dense disablePadding>{docs.map((x) => (
              <ListItem key={x.doc_id} disableGutters><ListItemText primary={<DocLink sid={d.sid} docId={x.doc_id} name={x.filename} />}
                secondary={`Uploaded by ${x.uploaded_by} on ${String(x.uploaded_at).slice(0, 10)}`} /></ListItem>))}</List>)}
          {(st.unreadable_documents ?? []).map((u: Any, i: number) => (
            <Alert key={i} severity="warning" sx={{ mt: 1 }}>Could not read {u.filename}: {plain(u.error)}</Alert>))}
        </Section>
      </Grid>
      <Grid size={12}>
        <Section title="Information captured" sub="Every item with where it came from and the date it applies to"
          action={<ActionDialog button="Record consent" title="Record consent to searches" submitLabel="Record" variant="outlined"
            perm={p.record_consent} sid={uploadSid(d)}
            fields={[{ name: "doc_id", label: "Document holding the consent", required: true, type: "document", options: docOptions(docs) },
            { name: "consent_date", label: "Date consent was given", required: true, type: "date" },
            { name: "value", label: "What was consented to (optional)" }]}
            onSubmit={(v) => act.mutateAsync({ action: "record_consent", body: v })}>
            <Typography variant="body2" color="text.secondary">A credit search needs the dealer's consent on file.</Typography>
          </ActionDialog>}>
          {(st.info_items ?? []).length === 0 ? <Empty>None captured yet.</Empty> : (
            <TableContainer><Table size="small">
              <TableHead><TableRow><TableCell>Information</TableCell><TableCell>Value</TableCell><TableCell>Source</TableCell><TableCell>Dated</TableCell><TableCell>Confidence</TableCell></TableRow></TableHead>
              <TableBody>{st.info_items.map((i: Any, n: number) => (
                <TableRow key={n}><TableCell>{nice(i.info_class)}</TableCell><TableCell>{i.value}</TableCell>
                  <TableCell>{i.doc_id && docById(i.doc_id) ? <DocLink sid={d.sid} docId={i.doc_id} name={i.source} /> : i.source}
                    {i.provider && <Typography variant="caption" color="text.secondary" display="block">{i.provider}</Typography>}</TableCell>
                  <TableCell>{i.as_at ?? "undated"}</TableCell>
                  <TableCell>{i.confidence === "low" ? <StatusChip tone="warning" label="Low: please verify" /> : nice(i.confidence ?? "")}</TableCell></TableRow>))}
              </TableBody></Table></TableContainer>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Information requested from the dealer">
          {(st.info_requests ?? []).length === 0 ? <Empty>None.</Empty> : (
            <Table size="small"><TableHead><TableRow><TableCell>Item</TableCell><TableCell>Sent to</TableCell><TableCell>Due</TableCell><TableCell>Status</TableCell></TableRow></TableHead>
              <TableBody>{st.info_requests.map((r: Any) => (
                <TableRow key={r.id}><TableCell>{r.item}</TableCell><TableCell>{r.recipient}</TableCell><TableCell>{r.due}</TableCell>
                  <TableCell><StatusChip tone={statusTone(r.status)} label={nice(r.status)} variant="outlined" /></TableCell></TableRow>))}</TableBody></Table>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Notes" action={<ActionDialog button="Add note" title="Meeting or call note" submitLabel="Add note" variant="text"
          perm={p.add_note}
          fields={[{ name: "text", label: "Note", required: true, multiline: true }, { name: "participants", label: "Participants (comma separated)" }]}
          onSubmit={(v) => act.mutateAsync({ action: "add_note", body: v })} />}>
          {(st.notes ?? []).length === 0 ? <Empty>No notes.</Empty> : st.notes.map((n: Any, i: number) => (
            <Typography key={i} variant="body2" sx={{ mb: 1 }}><b>{n.date}</b> {n.author}: {n.text}</Typography>))}
        </Section>
      </Grid>
    </Grid>
  );
}

// ---------------------------------------------------------------- Entity & registry
export function EvidenceTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  const theme = useTheme();
  const dark = theme.palette.mode === "dark";
  const reg = st.registry_record, provider = reg?.provider ?? "Companies House";
  const docs: Any[] = st.documents ?? [];
  const cr = typeof st.credit_reference === "object" ? st.credit_reference : null;
  const parties = d.parties ?? [];
  const discrepancies: Any[] = st.registry_discrepancies ?? [];
  const duplicates: Any[] = st.possible_duplicates ?? [];
  const openDiscrepancies = discrepancies.filter((x) => !x.resolved_by).length;
  const openDuplicates = duplicates.filter((x) => !x.resolved_by).length;

  const palette = dark
    ? {
      cardBg: "#1B1E1C",
      cardBorder: "rgba(255,255,255,0.09)",
      trayBg: "#141716",
      trayBorder: "rgba(255,255,255,0.08)",
      tileBg: "#1B1E1C",
      tileBorder: "rgba(255,255,255,0.08)",
      divider: "rgba(255,255,255,0.08)",
      ink: "#F2F1EC",
      inkSub: "#A2A8A3",
      inkMuted: "#7E8580",
      pillBg: "#242826",
      pillBorder: "rgba(255,255,255,0.12)",
      pillText: "#E2E1DB",
      emerald: "#2FA376",
      emeraldText: "#5CD19C",
      emeraldBg: "rgba(47, 163, 118, 0.15)",
      emeraldBorder: "rgba(47, 163, 118, 0.34)",
      amberText: "#F2BE63",
      amberBg: "rgba(240, 185, 90, 0.14)",
      amberBorder: "rgba(240, 185, 90, 0.34)",
      amberAccent: "#E5A93B",
      errorText: "#F4877C",
      errorBg: "rgba(242, 125, 114, 0.15)",
      errorBorder: "rgba(242, 125, 114, 0.34)",
      tealText: "#6CD0E4",
      tealBg: "rgba(95, 194, 214, 0.12)",
      tealBorder: "rgba(95, 194, 214, 0.30)",
      btnBg: "#222624",
      btnBorder: "rgba(255,255,255,0.16)",
      btnHoverBg: "#2A2F2C",
      rowHover: "rgba(255,255,255,0.03)",
    }
    : {
      cardBg: "#FFFFFF",
      cardBorder: "#DFDCD3",
      trayBg: "#F8F7F3",
      trayBorder: "#E8E5DD",
      tileBg: "#FFFFFF",
      tileBorder: "#E5E2D9",
      divider: "#ECE9E1",
      ink: "#181A17",
      inkSub: "#5C615B",
      inkMuted: "#777C76",
      pillBg: "#F4F2EC",
      pillBorder: "#DDD9CE",
      pillText: "#262925",
      emerald: "#134E3A",
      emeraldText: "#146C43",
      emeraldBg: "#EBF7F0",
      emeraldBorder: "#BCE3CE",
      amberText: "#9A5B00",
      amberBg: "#FEF5E6",
      amberBorder: "#F2D7A8",
      amberAccent: "#C77D12",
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

  const cardSx = {
    borderRadius: "12px",
    bgcolor: palette.cardBg,
    backgroundImage: "none",
    borderColor: palette.cardBorder,
    boxShadow: dark ? "none" : "0 1px 4px rgba(24, 24, 20, 0.03)",
    height: "100%",
  };

  const outlinedBtnWrapSx = {
    "& .MuiButton-outlined": {
      borderRadius: "8px",
      px: 1.6,
      py: 0.65,
      fontSize: 13,
      fontWeight: 600,
      bgcolor: palette.btnBg,
      borderColor: palette.btnBorder,
      color: palette.ink,
      "&:hover": {
        bgcolor: palette.btnHoverBg,
        borderColor: dark ? "rgba(255,255,255,0.26)" : "#B5B0A4",
      },
    },
  };

  const pill = (text: ReactNode, tone: "stone" | "emerald" | "amber" | "error" | "teal" = "stone", mono = false) => {
    const styles = tone === "emerald"
      ? { bg: palette.emeraldBg, border: palette.emeraldBorder, color: palette.emeraldText }
      : tone === "amber"
        ? { bg: palette.amberBg, border: palette.amberBorder, color: palette.amberText }
        : tone === "error"
          ? { bg: palette.errorBg, border: palette.errorBorder, color: palette.errorText }
          : tone === "teal"
            ? { bg: palette.tealBg, border: palette.tealBorder, color: palette.tealText }
            : { bg: palette.pillBg, border: palette.pillBorder, color: palette.pillText };
    return (
      <Box
        component="span"
        sx={{
          display: "inline-flex",
          alignItems: "center",
          px: 1.05,
          py: 0.25,
          borderRadius: "999px",
          border: "1px solid",
          borderColor: styles.border,
          bgcolor: styles.bg,
          color: styles.color,
          fontSize: 12,
          fontWeight: 600,
          lineHeight: 1.4,
          whiteSpace: "nowrap",
          ...(mono ? { fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace", letterSpacing: "0.01em" } : {}),
        }}
      >
        {text}
      </Box>
    );
  };

  const cardHeader = (title: ReactNode, sub?: ReactNode, action?: ReactNode, countBadge?: ReactNode) => (
    <Stack
      direction={{ xs: "column", sm: "row" }}
      spacing={1.5}
      justifyContent="space-between"
      alignItems={{ sm: "center" }}
      sx={{
        px: { xs: 2, sm: 2.75 },
        py: 2,
        borderBottom: "1px solid",
        borderColor: palette.divider,
      }}
    >
      <Box sx={{ minWidth: 0 }}>
        <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
          <Typography variant="h6" sx={{ fontSize: 16, fontWeight: 700, letterSpacing: "-0.015em", color: palette.ink }}>
            {title}
          </Typography>
          {countBadge}
        </Stack>
        {sub && (
          <Typography variant="body2" sx={{ mt: 0.3, fontSize: 13, color: palette.inkSub }}>
            {sub}
          </Typography>
        )}
      </Box>
      {action && <Box sx={{ flexShrink: 0, ...outlinedBtnWrapSx }}>{action}</Box>}
    </Stack>
  );

  const hasBothPanels = Boolean(reg?.entity && cr);

  return (
    <Grid container spacing={2.25}>
      {/* 1. Entity Registry & Credit Reference */}
      <Grid size={12}>
        <Card sx={cardSx}>
          {cardHeader(
            "Entity Registry & Credit Reference",
            reg?.retrieved
              ? `Verified ${String(reg.retrieved).slice(0, 10)} · Source: ${provider}`
              : "Populated automatically upon registry and credit reference verification",
            <ActionDialog
              button="Record credit report"
              title="Record a credit report"
              submitLabel="Record"
              variant="outlined"
              perm={p.record_credit_report}
              sid={uploadSid(d)}
              fields={[
                { name: "doc_id", label: "Report document", required: true, type: "document", options: docOptions(docs) },
                { name: "provider", label: "Provider (e.g. Experian, Equifax)", required: true },
                { name: "report_date", label: "Report date", required: true, type: "date" },
                { name: "result", label: "Result (score, band, key findings)", required: true, multiline: true },
                { name: "note", label: "Note (optional)" },
              ]}
              onSubmit={(v) => act.mutateAsync({ action: "record_credit_report", body: v })}
            >
              <Typography variant="body2" color="text.secondary">
                Record a credit bureau report when automated lookup is unavailable or when overriding public-record indicators. Validity is assessed from the report date.
              </Typography>
            </ActionDialog>,
          )}
          <CardContent sx={{ px: { xs: 2, sm: 2.75 }, py: 2.25 }}>
            {!reg && !cr ? (
              <Box sx={{ p: 2, borderRadius: "10px", bgcolor: palette.trayBg, border: "1px solid", borderColor: palette.trayBorder }}>
                <Typography variant="body2" sx={{ color: palette.inkSub }}>
                  Registry and credit reference checks have not yet been executed.
                </Typography>
              </Box>
            ) : (
              <Stack spacing={2}>
                {reg?.status === "not_found" && (
                  <Alert severity="error" sx={{ borderRadius: "8px" }}>
                    Company number <b>{reg.registered_number}</b> was not found on {provider} (checked {String(reg.retrieved).slice(0, 10)}). Resolution by the Case Owner is required prior to submission.
                    {isSafeHttpUrl(reg.verification_url) && (
                      <Box sx={{ mt: 0.5 }}>
                        <Link
                          href={reg.verification_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          underline="hover"
                          variant="caption"
                          sx={{ display: "inline-flex", alignItems: "center", gap: 0.4, fontWeight: 600 }}
                        >
                          View on {provider} <OpenInNewIcon sx={{ fontSize: 12 }} />
                        </Link>
                      </Box>
                    )}
                  </Alert>
                )}

                {reg?.status === "unavailable" && !st.registry_verification && (
                  <Alert
                    severity="warning"
                    sx={{ borderRadius: "8px", alignItems: "center" }}
                    action={
                      <Box sx={outlinedBtnWrapSx}>
                        <ActionDialog
                          button="Record registry verification"
                          title="Record a manual registry verification"
                          submitLabel="Record"
                          variant="outlined"
                          perm={p.record_registry_verification}
                          sid={uploadSid(d)}
                          fields={[
                            { name: "doc_id", label: "Evidence document (e.g. Companies House extract)", required: true, type: "document", options: docOptions(docs) },
                            { name: "source", label: "Where you checked (e.g. Companies House website)", required: true },
                            { name: "checked_date", label: "Date checked", required: true, type: "date", initial: today() },
                            { name: "outcome", label: "Outcome", options: ["matches supplied details", "differences found"] },
                            { name: "details", label: "What was checked (name, number, status, directors, shareholders) and any differences", required: true, multiline: true },
                          ]}
                          onSubmit={(v) => act.mutateAsync({ action: "record_registry_verification", body: v })}
                        >
                          <Typography variant="body2" color="text.secondary">
                            Automated Companies House verification is unavailable. Verify company particulars manually via the official register, attach supporting evidence, and record your findings. Selecting &ldquo;Differences found&rdquo; maintains the submission hold until resolved or cleared by an authorised exception.
                          </Typography>
                        </ActionDialog>
                      </Box>
                    }
                  >
                    Automated lookup via {provider} was unavailable on {String(reg.retrieved).slice(0, 10)}. An Onboarding Analyst must complete a manual registry verification with supporting evidence.
                  </Alert>
                )}

                {st.registry_verification && (
                  <Box
                    sx={{
                      p: 2,
                      borderRadius: "10px",
                      bgcolor: palette.trayBg,
                      border: "1px solid",
                      borderColor: palette.trayBorder,
                    }}
                  >
                    <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                      <Typography variant="body2" sx={{ fontWeight: 700, color: palette.ink }}>
                        Manual Registry Verification
                      </Typography>
                      <Typography variant="caption" sx={{ color: palette.inkSub }}>
                        {st.registry_verification.source} · Verified {st.registry_verification.as_at}
                      </Typography>
                      {pill(
                        st.registry_verification.outcome,
                        st.registry_verification.outcome === "differences found" ? "amber" : "emerald",
                      )}
                      {reg?.status !== "unavailable" && pill("Superseded by live registry record", "stone")}
                    </Stack>
                    <Typography variant="body2" sx={{ mt: 1, whiteSpace: "pre-wrap", color: palette.ink }}>
                      {st.registry_verification.details}
                    </Typography>
                    <Typography variant="caption" display="block" sx={{ mt: 0.75, color: palette.inkSub }}>
                      Evidence: <DocLink sid={d.sid} docId={st.registry_verification.document?.doc_id} name={st.registry_verification.document?.filename} />
                      {" "}· Recorded by {st.registry_verification.recorded_by} on {st.registry_verification.recorded_on}
                    </Typography>
                  </Box>
                )}

                {(reg?.entity || cr) && (
                  <Grid container spacing={2}>
                    {reg?.entity && (
                      <Grid size={{ xs: 12, lg: hasBothPanels ? 7 : 12 }}>
                        <Box
                          sx={{
                            p: 2.25,
                            height: "100%",
                            borderRadius: "10px",
                            bgcolor: palette.trayBg,
                            border: "1px solid",
                            borderColor: palette.trayBorder,
                          }}
                        >
                          <Stack spacing={1.75}>
                            <Stack direction="row" spacing={1} justifyContent="space-between" alignItems="flex-start" flexWrap="wrap" useFlexGap>
                              <Stack direction="row" spacing={0.85} alignItems="center" flexWrap="wrap" useFlexGap>
                                <Typography sx={{ fontSize: 15.5, fontWeight: 700, letterSpacing: "-0.01em", color: palette.ink }}>
                                  {reg.entity.name}
                                </Typography>
                                {reg.entity.registered_number && pill(reg.entity.registered_number, "stone", true)}
                                {reg.entity.legal_form && pill(nice(reg.entity.legal_form), "stone")}
                                {pill(nice(reg.status ?? "unknown"), reg.status === "active" ? "emerald" : "error")}
                              </Stack>
                              {isSafeHttpUrl(reg.verification_url) && (
                                <Link
                                  href={reg.verification_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  underline="hover"
                                  sx={{
                                    display: "inline-flex",
                                    alignItems: "center",
                                    gap: 0.45,
                                    fontSize: 13,
                                    fontWeight: 600,
                                    color: palette.emeraldText,
                                    flexShrink: 0,
                                  }}
                                >
                                  View on {provider} <OpenInNewIcon sx={{ fontSize: 14 }} />
                                </Link>
                              )}
                            </Stack>

                            {reg.entity.registered_address && (
                              <Box>
                                <Typography sx={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.05em", textTransform: "uppercase", color: palette.inkMuted, mb: 0.35 }}>
                                  Registered Office
                                </Typography>
                                <Typography variant="body2" sx={{ fontSize: 13.5, color: palette.ink }}>
                                  {reg.entity.registered_address}
                                </Typography>
                              </Box>
                            )}

                            {reg.charges && typeof reg.charges === "object" && (
                              <Stack
                                direction="row"
                                spacing={2}
                                flexWrap="wrap"
                                useFlexGap
                                alignItems="center"
                                sx={{
                                  py: 1,
                                  borderTop: "1px solid",
                                  borderBottom: "1px solid",
                                  borderColor: palette.divider,
                                }}
                              >
                                <Typography variant="body2" sx={{ fontSize: 13, color: palette.inkSub }}>
                                  Charges:{" "}
                                  <Box component="span" sx={{ fontWeight: 700, color: palette.ink }}>
                                    {reg.charges.total} total
                                  </Box>{" "}
                                  ({reg.charges.outstanding} outstanding · {reg.charges.satisfied} satisfied)
                                </Typography>
                                <Stack direction="row" spacing={0.75} alignItems="center">
                                  <Box
                                    sx={{
                                      width: 7,
                                      height: 7,
                                      borderRadius: "50%",
                                      bgcolor: reg.has_insolvency_history ? palette.errorText : palette.emerald,
                                    }}
                                  />
                                  <Typography variant="body2" sx={{ fontSize: 13, color: palette.inkSub }}>
                                    Insolvency History:{" "}
                                    <Box
                                      component="span"
                                      sx={{
                                        fontWeight: 700,
                                        color: reg.has_insolvency_history ? palette.errorText : palette.ink,
                                      }}
                                    >
                                      {reg.has_insolvency_history ? "Recorded" : "None recorded"}
                                    </Box>
                                  </Typography>
                                </Stack>
                              </Stack>
                            )}

                            {Array.isArray(reg.directors) && reg.directors.length > 0 && (
                              <Box>
                                <Typography sx={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.05em", textTransform: "uppercase", color: palette.inkMuted, mb: 0.85 }}>
                                  Registered Directors ({reg.directors.length})
                                </Typography>
                                <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
                                  {reg.directors.map((name: string, idx: number) => (
                                    <Box
                                      key={`${name}-${idx}`}
                                      component="span"
                                      sx={{
                                        px: 1.2,
                                        py: 0.4,
                                        borderRadius: "999px",
                                        bgcolor: palette.tileBg,
                                        border: "1px solid",
                                        borderColor: palette.tileBorder,
                                        fontSize: 12.5,
                                        fontWeight: 500,
                                        color: palette.ink,
                                      }}
                                    >
                                      {name}
                                    </Box>
                                  ))}
                                </Stack>
                              </Box>
                            )}

                            {Array.isArray(reg.shareholders) && reg.shareholders.length > 0 && (
                              <Box>
                                <Typography sx={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.05em", textTransform: "uppercase", color: palette.inkMuted, mb: 0.85 }}>
                                  Persons with Significant Control (PSC) &amp; Shareholders
                                </Typography>
                                <Stack direction="row" spacing={0.75} flexWrap="wrap" useFlexGap>
                                  {reg.shareholders.map((s: Any, idx: number) => (
                                    <Box
                                      key={`${s.name}-${idx}`}
                                      component="span"
                                      sx={{
                                        px: 1.2,
                                        py: 0.4,
                                        borderRadius: "999px",
                                        bgcolor: palette.tileBg,
                                        border: "1px solid",
                                        borderColor: palette.tileBorder,
                                        fontSize: 12.5,
                                        color: palette.ink,
                                      }}
                                    >
                                      <b>{s.name}</b>
                                      {s.ownership_band ? ` · ${s.ownership_band}` : s.pct != null ? ` · ${s.pct}%` : ""}
                                    </Box>
                                  ))}
                                </Stack>
                              </Box>
                            )}
                          </Stack>
                        </Box>
                      </Grid>
                    )}

                    {cr && (
                      <Grid size={{ xs: 12, lg: hasBothPanels ? 5 : 12 }}>
                        <Box
                          sx={{
                            p: 2.25,
                            height: "100%",
                            borderRadius: "10px",
                            bgcolor: palette.trayBg,
                            border: "1px solid",
                            borderColor: palette.trayBorder,
                          }}
                        >
                          {cr.basis === "manual_report" ? (
                            <Stack spacing={1.5}>
                              <Stack direction="row" spacing={1} justifyContent="space-between" alignItems="flex-start" flexWrap="wrap" useFlexGap>
                                <Box>
                                  <Typography sx={{ fontSize: 15, fontWeight: 700, color: palette.ink }}>
                                    Bureau Credit Report
                                  </Typography>
                                  <Typography variant="caption" sx={{ color: palette.inkSub }}>
                                    {cr.provider} · Dated {cr.as_at}
                                  </Typography>
                                </Box>
                                {pill("Manual Bureau Report", "stone")}
                              </Stack>
                              <Box
                                sx={{
                                  p: 1.5,
                                  borderRadius: "8px",
                                  bgcolor: palette.tileBg,
                                  border: "1px solid",
                                  borderColor: palette.tileBorder,
                                }}
                              >
                                <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", color: palette.ink }}>
                                  {cr.result}
                                </Typography>
                                {cr.note && (
                                  <Typography variant="caption" display="block" sx={{ mt: 0.75, color: palette.inkSub }}>
                                    {cr.note}
                                  </Typography>
                                )}
                              </Box>
                              <Typography variant="caption" sx={{ color: palette.inkSub }}>
                                Report: <DocLink sid={d.sid} docId={cr.document?.doc_id} name={cr.document?.filename} /> · Recorded by {cr.recorded_by} on {cr.retrieved}
                              </Typography>
                            </Stack>
                          ) : (
                            <Stack spacing={1.75}>
                              <Stack direction="row" spacing={1} justifyContent="space-between" alignItems="flex-start" flexWrap="wrap" useFlexGap>
                                <Box>
                                  <Typography sx={{ fontSize: 15, fontWeight: 700, color: palette.ink }}>
                                    Credit Reference Assessment
                                  </Typography>
                                  <Typography variant="caption" sx={{ color: palette.inkSub }}>
                                    {cr.provider}
                                  </Typography>
                                </Box>
                                {typeof cr.risk_band === "string" && pill(
                                  nice(cr.risk_band),
                                  cr.risk_band === "low_public_risk" ? "emerald" : cr.risk_band === "elevated_public_risk" ? "amber" : "error",
                                )}
                              </Stack>

                              <Grid container spacing={1.25}>
                                {[
                                  {
                                    label: "Accounts Overdue",
                                    value: cr.accounts_overdue ? "Yes" : "No",
                                    color: cr.accounts_overdue ? palette.errorText : palette.emeraldText,
                                  },
                                  {
                                    label: "Confirmation Statement",
                                    value: cr.confirmation_statement_overdue ? "Overdue" : "Up to date",
                                    color: cr.confirmation_statement_overdue ? palette.errorText : palette.emeraldText,
                                  },
                                  {
                                    label: "Outstanding Charges",
                                    value: cr.charges_outstanding ?? "—",
                                    color: palette.ink,
                                  },
                                  {
                                    label: "Assessment Date",
                                    value: String(cr.retrieved ?? cr.as_at ?? "").slice(0, 10) || "—",
                                    color: palette.ink,
                                  },
                                ].map((item) => (
                                  <Grid key={item.label} size={6}>
                                    <Box
                                      sx={{
                                        p: 1.35,
                                        borderRadius: "8px",
                                        bgcolor: palette.tileBg,
                                        border: "1px solid",
                                        borderColor: palette.tileBorder,
                                      }}
                                    >
                                      <Typography sx={{ fontSize: 11.5, color: palette.inkSub, mb: 0.35 }}>
                                        {item.label}
                                      </Typography>
                                      <Typography sx={{ fontSize: 14, fontWeight: 700, color: item.color }}>
                                        {item.value}
                                      </Typography>
                                    </Box>
                                  </Grid>
                                ))}
                              </Grid>

                              {Array.isArray(cr.evidence_items) && cr.evidence_items.length > 0 && (() => {
                                const items = cr.evidence_items.filter((x: Any) => x && (x.source || x.title || x.url || x.citation));
                                if (!items.length) return null;
                                const cleanCitation = (raw?: string | null) => {
                                  if (!raw) return "";
                                  const parts = String(raw).split(";").map((s) => s.trim()).filter(Boolean);
                                  const filtered = reg?.entity
                                    ? parts.filter((s) => !/^(?:status\s*:|charges\b|insolvency\s+history\s*:)/i.test(s))
                                    : parts;
                                  return filtered.join(" · ");
                                };
                                return (
                                  <Box sx={{ pt: 1.25, borderTop: "1px solid", borderColor: palette.divider }}>
                                    <Typography sx={{ fontSize: 11, fontWeight: 700, letterSpacing: "0.05em", textTransform: "uppercase", color: palette.inkMuted, mb: 0.85 }}>
                                      Source Evidence
                                    </Typography>
                                    <Stack spacing={0.85}>
                                      {items.map((item: Any, idx: number) => {
                                        const note = [
                                          cleanCitation(item.citation),
                                          item.date && !String(item.title ?? "").includes(String(item.date)) ? item.date : "",
                                        ].filter(Boolean).join(" · ");
                                        return (
                                          <Box
                                            key={idx}
                                            sx={{
                                              px: 1.35,
                                              py: 1,
                                              borderRadius: "8px",
                                              bgcolor: palette.tileBg,
                                              border: "1px solid",
                                              borderColor: palette.tileBorder,
                                            }}
                                          >
                                            <Stack direction="row" spacing={0.85} alignItems="center" flexWrap="wrap" useFlexGap>
                                              {pill(item.source || "External source", "stone")}
                                              {isSafeHttpUrl(item.url) ? (
                                                <Link
                                                  href={item.url}
                                                  target="_blank"
                                                  rel="noopener noreferrer"
                                                  underline="hover"
                                                  sx={{
                                                    display: "inline-flex",
                                                    alignItems: "center",
                                                    gap: 0.4,
                                                    fontSize: 12.5,
                                                    fontWeight: 600,
                                                    color: palette.emeraldText,
                                                    wordBreak: "break-word",
                                                  }}
                                                >
                                                  <span>{item.title || item.url}</span>
                                                  <OpenInNewIcon sx={{ fontSize: 13, flexShrink: 0 }} />
                                                </Link>
                                              ) : (
                                                item.title && (
                                                  <Typography sx={{ fontSize: 12.5, fontWeight: 600, color: palette.ink, wordBreak: "break-word" }}>
                                                    {item.title}
                                                  </Typography>
                                                )
                                              )}
                                            </Stack>
                                            {note && (
                                              <Typography variant="caption" display="block" sx={{ mt: 0.5, fontSize: 12, color: palette.inkSub, wordBreak: "break-word" }}>
                                                {note}
                                              </Typography>
                                            )}
                                          </Box>
                                        );
                                      })}
                                    </Stack>
                                  </Box>
                                );
                              })()}
                            </Stack>
                          )}
                        </Box>
                      </Grid>
                    )}
                  </Grid>
                )}
              </Stack>
            )}
          </CardContent>
        </Card>
      </Grid>

      {/* 2. Associated Parties & Officers (Full Width) */}
      <Grid size={12}>
        <Card sx={cardSx}>
          {cardHeader(
            "Associated Parties & Officers",
            "Unique party references ensure unambiguous identification across screening, checks, and audit records.",
            undefined,
            parties.length > 1 ? pill(parties.length, "stone") : undefined,
          )}
          <CardContent sx={{ px: { xs: 2, sm: 2.75 }, py: 2.25 }}>
            {parties.length <= 1 ? (
              <Box sx={{ p: 2, borderRadius: "10px", bgcolor: palette.trayBg, border: "1px solid", borderColor: palette.trayBorder }}>
                <Typography variant="body2" sx={{ color: palette.inkSub }}>
                  No associated parties recorded yet.
                </Typography>
              </Box>
            ) : (
              <TableContainer
                sx={{
                  borderRadius: "10px",
                  border: "1px solid",
                  borderColor: palette.trayBorder,
                  overflowX: "auto",
                }}
              >
                <Table
                  size="small"
                  sx={{
                    "& .MuiTableCell-head": {
                      bgcolor: palette.trayBg,
                      color: palette.inkMuted,
                      fontSize: 11.5,
                      fontWeight: 700,
                      letterSpacing: "0.05em",
                      textTransform: "uppercase",
                      py: 1.35,
                      px: 1.75,
                      borderBottomColor: palette.trayBorder,
                    },
                    "& .MuiTableCell-body": {
                      py: 1.45,
                      px: 1.75,
                      fontSize: 13.5,
                      color: palette.ink,
                      borderBottomColor: palette.divider,
                      verticalAlign: "middle",
                    },
                    "& tbody tr:last-child td": { borderBottom: 0 },
                    "& tbody tr:hover": { bgcolor: palette.rowHover },
                  }}
                >
                  <TableHead>
                    <TableRow>
                      <TableCell sx={{ width: 96 }}>Reference</TableCell>
                      <TableCell>Party Name</TableCell>
                      <TableCell>Role(s)</TableCell>
                      <TableCell sx={{ width: 110 }}>Ownership</TableCell>
                      <TableCell>Identifiers</TableCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {parties.map((x) => {
                      const pctText = x.pct != null && String(x.pct).trim() !== ""
                        ? (String(x.pct).includes("%") ? String(x.pct) : `${x.pct}%`)
                        : "—";
                      const idText = identifiers(x);
                      return (
                        <TableRow key={x.party_id} sx={{ opacity: x.dismissed ? 0.56 : 1 }}>
                          <TableCell>{pill(x.party_id, "stone", true)}</TableCell>
                          <TableCell>
                            <Stack direction="row" spacing={0.85} alignItems="center" flexWrap="wrap" useFlexGap>
                              <Typography variant="body2" sx={{ fontWeight: 650, fontSize: 13.5, color: palette.ink }}>
                                {x.name}
                              </Typography>
                              {x.source === "Companies House" && pill("Companies House", "teal")}
                              {x.dismissed && pill("Dismissed", "stone")}
                              {!x.dismissed && x.name_resolved === false && pill("Unconfirmed identity · Sanctions on hold", "amber")}
                            </Stack>
                            {Array.isArray(x.aliases) && x.aliases.length > 0 && (
                              <Typography variant="caption" display="block" sx={{ mt: 0.35, color: palette.inkSub }}>
                                Supplied name: {x.aliases.join(", ")}
                              </Typography>
                            )}
                          </TableCell>
                          <TableCell>
                            <Stack direction="row" spacing={0.65} alignItems="center" flexWrap="wrap" useFlexGap>
                              {x.roles.map((r) => (
                                <Box
                                  key={r}
                                  component="span"
                                  sx={{
                                    px: 1.05,
                                    py: 0.2,
                                    borderRadius: "999px",
                                    border: "1px solid",
                                    borderColor: palette.pillBorder,
                                    bgcolor: palette.tileBg,
                                    fontSize: 12,
                                    fontWeight: 500,
                                    color: palette.ink,
                                  }}
                                >
                                  {nice(r)}
                                </Box>
                              ))}
                              {!x.individual && x.party_id !== "P-0" && (
                                <Typography variant="caption" sx={{ color: palette.inkSub }}>
                                  (Corporate)
                                </Typography>
                              )}
                            </Stack>
                          </TableCell>
                          <TableCell sx={{ fontVariantNumeric: "tabular-nums", color: pctText === "—" ? palette.inkMuted : palette.ink }}>
                            {pctText}
                          </TableCell>
                          <TableCell>
                            {idText ? (
                              <Typography variant="body2" sx={{ fontSize: 13, color: palette.inkSub }}>
                                {idText}
                              </Typography>
                            ) : (
                              <Typography variant="caption" sx={{ fontStyle: "italic", color: palette.inkMuted }}>
                                No additional identifiers on file (matched by name)
                              </Typography>
                            )}
                          </TableCell>
                        </TableRow>
                      );
                    })}
                  </TableBody>
                </Table>
              </TableContainer>
            )}
          </CardContent>
        </Card>
      </Grid>

      {/* 3. Registry Discrepancies */}
      <Grid size={{ xs: 12, lg: 7 }}>
        <Card sx={cardSx}>
          {cardHeader(
            "Registry Discrepancies",
            reg?.status === "not_found"
              ? `Entity not located on ${provider}`
              : reg?.status === "unavailable"
                ? `Automated lookup via ${provider} unavailable`
                : "Material differences identified between dealer-supplied information and official registry records.",
            undefined,
            discrepancies.length > 0 ? pill(openDiscrepancies > 0 ? `${openDiscrepancies} open` : "Resolved", openDiscrepancies > 0 ? "amber" : "emerald") : undefined,
          )}
          <CardContent sx={{ px: { xs: 2, sm: 2.75 }, py: 2.25 }}>
            {discrepancies.length === 0 ? (
              reg?.status === "unavailable" ? (
                <Alert severity="warning" sx={{ borderRadius: "8px" }}>
                  Registry comparison could not be completed while automated lookup was unavailable.
                </Alert>
              ) : (
                <Stack
                  direction="row"
                  spacing={1}
                  alignItems="center"
                  sx={{
                    p: 2,
                    borderRadius: "10px",
                    bgcolor: palette.trayBg,
                    border: "1px solid",
                    borderColor: palette.trayBorder,
                  }}
                >
                  <CheckCircleIcon sx={{ fontSize: 18, color: palette.emeraldText, flexShrink: 0 }} />
                  <Typography variant="body2" sx={{ color: palette.ink }}>
                    No discrepancies found between supplied information and official registry records.
                  </Typography>
                </Stack>
              )
            ) : (
              <Stack spacing={1.5}>
                {discrepancies.map((x: Any, i: number) => {
                  const resolved = Boolean(x.resolved_by);
                  return (
                    <Box
                      key={i}
                      sx={{
                        p: 1.75,
                        borderRadius: "10px",
                        bgcolor: resolved ? palette.trayBg : palette.amberBg,
                        border: "1px solid",
                        borderColor: resolved ? palette.trayBorder : palette.amberBorder,
                        borderLeftWidth: 3.5,
                        borderLeftColor: resolved ? palette.emerald : palette.amberAccent,
                      }}
                    >
                      <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5} justifyContent="space-between" alignItems={{ sm: "center" }}>
                        <Box sx={{ minWidth: 0 }}>
                          <Stack direction="row" spacing={0.85} alignItems="center" flexWrap="wrap" useFlexGap>
                            <Typography variant="body2" sx={{ fontWeight: 700, color: palette.ink }}>
                              {nice(x.field)}
                            </Typography>
                            {x.party_id && pill(x.party_id, "stone", true)}
                            {x.registry_party_id && pill(`Added as ${x.registry_party_id}`, "teal")}
                            {x.officer_id && pill(`Officer ${x.officer_id}`, "stone", true)}
                            {resolved && pill("Resolved", "emerald")}
                          </Stack>
                          <Typography variant="body2" sx={{ mt: 0.6, fontSize: 13.5, color: palette.ink }}>
                            {plain(x.issue)}
                          </Typography>
                          <Typography variant="caption" display="block" sx={{ mt: 0.5, fontSize: 12.5, color: palette.inkSub }}>
                            Supplied: <Box component="span" sx={{ fontWeight: 600, color: palette.ink }}>{x.supplied ?? "None"}</Box>
                            {" "}→ Registry: <Box component="span" sx={{ fontWeight: 600, color: palette.ink }}>{x.registry ?? "None"}</Box>
                          </Typography>
                          {resolved && (
                            <Typography variant="caption" display="block" sx={{ mt: 0.75, fontWeight: 600, color: palette.emeraldText }}>
                              Resolved by {x.resolved_by}{x.resolution_mode ? ` (${nice(x.resolution_mode).toLowerCase()})` : ""}: {x.resolution}
                              {Array.isArray(x.auto_screened) && x.auto_screened.length > 0 && ` · Auto-screened: ${x.auto_screened.join(", ")}`}
                            </Typography>
                          )}
                        </Box>
                        {!resolved && (
                          <Box sx={{ flexShrink: 0, ...outlinedBtnWrapSx }}>
                            {p.resolve_discrepancy?.allowed ? (
                              <DiscrepancyDialog
                                discrepancy={x}
                                party={x.party_id ? parties.find((q) => q.party_id === x.party_id) : undefined}
                                verificationUrl={reg?.verification_url}
                                providerName={reg?.provider}
                                onSubmit={(payload) => act.mutateAsync({ action: "resolve_discrepancy", body: { ...payload, idx: i, _prereq: d.prereq[`disc:${i}`] } })}
                              />
                            ) : (
                              <Locked button="Resolve" perm={p.resolve_discrepancy} />
                            )}
                          </Box>
                        )}
                      </Stack>
                    </Box>
                  );
                })}
              </Stack>
            )}
          </CardContent>
        </Card>
      </Grid>

      {/* 4. Potential Duplicate Parties */}
      <Grid size={{ xs: 12, lg: 5 }}>
        <Card sx={cardSx}>
          {cardHeader(
            "Potential Duplicate Parties",
            "Records sharing a name without distinguishing identifiers. Resolution requires Case Owner confirmation.",
            undefined,
            duplicates.length > 0 ? pill(openDuplicates > 0 ? `${openDuplicates} open` : "Resolved", openDuplicates > 0 ? "amber" : "emerald") : undefined,
          )}
          <CardContent sx={{ px: { xs: 2, sm: 2.75 }, py: 2.25 }}>
            {duplicates.length === 0 ? (
              <Stack
                direction="row"
                spacing={1}
                alignItems="center"
                sx={{
                  p: 2,
                  borderRadius: "10px",
                  bgcolor: palette.trayBg,
                  border: "1px solid",
                  borderColor: palette.trayBorder,
                }}
              >
                <CheckCircleIcon sx={{ fontSize: 18, color: palette.emeraldText, flexShrink: 0 }} />
                <Typography variant="body2" sx={{ color: palette.ink }}>
                  No potential duplicate parties identified.
                </Typography>
              </Stack>
            ) : (
              <Stack spacing={1.5}>
                {duplicates.map((x: Any, i: number) => {
                  const both = (x.party_ids as string[]).map((id) => parties.find((q) => q.party_id === id));
                  const resolved = Boolean(x.resolved_by);
                  return (
                    <Box
                      key={x.id}
                      sx={{
                        p: 1.75,
                        borderRadius: "10px",
                        bgcolor: resolved ? palette.trayBg : palette.amberBg,
                        border: "1px solid",
                        borderColor: resolved ? palette.trayBorder : palette.amberBorder,
                        borderLeftWidth: 3.5,
                        borderLeftColor: resolved ? palette.emerald : palette.amberAccent,
                      }}
                    >
                      <Stack direction="row" spacing={1} justifyContent="space-between" alignItems="center" flexWrap="wrap" useFlexGap>
                        <Box sx={{ minWidth: 0 }}>
                          <Stack direction="row" spacing={0.65} alignItems="center" flexWrap="wrap" useFlexGap>
                            {(x.party_ids as string[]).map((id) => <Box key={id} component="span">{pill(id, "stone", true)}</Box>)}
                            {resolved && pill(x.outcome === "merge" ? "Merged" : "Distinct", "emerald")}
                          </Stack>
                          <Typography variant="body2" sx={{ mt: 0.65, color: palette.ink }}>
                            Share the name <b>{x.name}</b>
                          </Typography>
                          {resolved && (
                            <Typography variant="caption" display="block" sx={{ mt: 0.5, fontWeight: 600, color: palette.emeraldText }}>
                              {x.outcome === "merge" ? "Merged" : "Distinct individuals"} · {x.resolved_by}: {x.reason}
                            </Typography>
                          )}
                        </Box>
                        {!resolved && (
                          <Box sx={{ flexShrink: 0, ...outlinedBtnWrapSx }}>
                            <ActionDialog
                              button="Decide"
                              title={`Potential duplicate: ${x.party_ids.join(" / ")}`}
                              submitLabel="Record decision"
                              variant="outlined"
                              perm={p.resolve_duplicate_party}
                              fields={[
                                {
                                  name: "outcome",
                                  label: "Decision",
                                  options: [
                                    { value: "distinct", label: "Distinct individuals — retain both records" },
                                    { value: "merge", label: "Same individual — merge into primary reference" },
                                  ],
                                },
                                { name: "reason", label: "Rationale (supporting evidence)", required: true, multiline: true },
                              ]}
                              onSubmit={(v) => act.mutateAsync({ action: "resolve_duplicate_party", body: { ...v, idx: i, _prereq: d.prereq[`dup:${i}`] } })}
                            >
                              {both.map((q, n) => q && (
                                <Alert key={n} severity="info">
                                  <b>{q.name} ({q.party_id})</b>: {q.roles.map(nice).join(", ")}. {identifiers(q) || "No identifiers on file."}
                                  {" "}Checks: {(st.checks ?? []).filter((c: Any) => c.party_id === q.party_id).map((c: Any) => `${nice(c.check)} ${nice(c.result).toLowerCase()}`).join(", ") || "none"}.
                                </Alert>
                              ))}
                            </ActionDialog>
                          </Box>
                        )}
                      </Stack>
                    </Box>
                  );
                })}
              </Stack>
            )}
          </CardContent>
        </Card>
      </Grid>
    </Grid>
  );
}

/** "Name (P-n)" for any record that carries a party reference (hits, dispositions). */
function partyLabel(x: Any): string { return `${x.party_name ?? x.party ?? "?"} (${x.party_id ?? "no ref."})`; }
function identifiers(q?: Party): string {
  if (!q) return "";
  return [q.dob && `born ${q.dob}`, q.nationality, q.ch_officer_id && `officer ${q.ch_officer_id}`,
  q.company_number && `company ${q.company_number}`].filter(Boolean).join(" · ");
}

// ---------------------------------------------------------------- Checks
export function ChecksTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, lg: 7 }}>
        <Section title="Required checks" sub="Every check each party needs for this type of case">
          {!d.gate ? <Empty>Run preparation first.</Empty> : (
            <TableContainer><Table size="small">
              <TableHead><TableRow><TableCell>Party</TableCell><TableCell>Check</TableCell><TableCell>Status</TableCell><TableCell>Reason and evidence</TableCell></TableRow></TableHead>
              <TableBody>{d.gate.check_register.map((c, i) => (
                <TableRow key={i}><TableCell>{c.party_id === "relationship" ? c.party : `${c.party} (${c.party_id})`}</TableCell><TableCell>{nice(c.check)}</TableCell>
                  <TableCell>
                    <Stack direction="row" spacing={0.5} alignItems="center" flexWrap="wrap" useFlexGap>
                      <StatusChip tone={statusTone(c.status)} label={nice(c.status) + (c.manual ? " · by a person" : "")} />
                      {c.list_version && <Chip size="small" variant="outlined" label={`List ${c.list_version}`} />}
                    </Stack>
                  </TableCell>
                  <TableCell>
                    {c.reason && <Typography variant="caption" display="block">{plain(c.reason)}</Typography>}
                    {c.tool_used && (
                      <Typography variant="caption" color="text.secondary" display="block">
                        <b>{String(c.tool_used)}</b>{c.check_date ? ` · ${String(c.check_date)}` : ""}
                      </Typography>
                    )}
                    <EvidenceSources items={c.evidence_items} sourcesSearched={c.sources_searched}
                      fallbackText={c.evidence_ref ? String(c.evidence_ref) : null} compact />
                  </TableCell></TableRow>))}</TableBody>
            </Table></TableContainer>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, lg: 5 }}>
        <Section title="Screening matches to review" sub="Only a Financial Crime Analyst can decide. The agents never clear a match.">
          {(st.hits_open ?? []).length === 0 ? <Empty>None waiting.</Empty> : (
            <Stack spacing={1.5}>{st.hits_open.map((h: Any, i: number) => (
              <Alert key={i} severity="error" action={
                <ActionDialog button="Decide" title={`Screening match: ${partyLabel(h)}, ${nice(h.check)}`} submitLabel="Record decision" color="error"
                  perm={p.disposition_hit}
                  fields={[{
                    name: "disposition", label: "Decision", options: [{ value: "false positive", label: "Not a match (false positive)" },
                    { value: "true match", label: "Confirmed match" }]
                  },
                  { name: "rationale", label: "Rationale", required: true, multiline: true }]}
                  onSubmit={(v) => act.mutateAsync({ action: "disposition_hit", body: { ...v, idx: i, _prereq: d.prereq[`hit:${i}`] } })}>
                  <Alert severity="warning">
                    {nice(h.result)} for <b>{partyLabel(h)}</b> ({nice(h.check)}). {identifiers(d.parties.find((q) => q.party_id === h.party_id)) || "No identifiers on file."}
                    {" "}A confirmed match stops the case and is escalated. Do not tell the dealer.
                  </Alert>
                  <Box sx={{ border: 1, borderColor: "divider", borderRadius: 1.5, p: 1.25 }}>
                    <Typography variant="caption" fontWeight={600} display="block">Sources searched and evidence</Typography>
                    <EvidenceSources items={h.evidence_items} sourcesSearched={h.sources_searched} fallbackText={h.evidence_ref ?? "—"} />
                  </Box>
                </ActionDialog>}>
                <Typography variant="body2"><b>{nice(h.result)}</b>: {partyLabel(h)}, {nice(h.check)}</Typography>
                <EvidenceSources items={h.evidence_items} sourcesSearched={h.sources_searched} fallbackText={h.evidence_ref} compact />
              </Alert>))}</Stack>)}
          {(st.hit_dispositions ?? []).map((x: Any, i: number) => (
            <Typography key={i} variant="caption" display="block" sx={{ mt: 1 }}>{partyLabel(x)}, {nice(x.check)}: <b>{x.disposition}</b> by {x.by}. {x.rationale}</Typography>))}
        </Section>
        <Section title="Customer risk assessment">
          {st.applicability?.activities?.cra?.decision === "REUSE"
            ? <Alert severity="success">Covered by the assessment from {st.applicability.source.case_id}</Alert>
            : st.cra_recorded_by && !d.gate?.check_register?.some((r: Any) => r.check === "cra" && r.status === "reperform") ? (<Stack spacing={0.5}><Typography color="success.main"><CheckCircleIcon fontSize="small" sx={{ verticalAlign: "middle", mr: 0.5 }} />
              {label(String(st.cra?.outcome ?? ""))} risk, recorded by {st.cra_recorded_by}</Typography>{st.cra && <Typography variant="body2">{st.cra.basis}</Typography>}</Stack>)
              : <ActionDialog button="Record risk assessment" title="Customer risk assessment" submitLabel="Record"
                perm={p.record_cra}
                fields={[{ name: "outcome", label: "Risk", options: [{ value: "low", label: "Low" }, { value: "medium", label: "Medium" }, { value: "high", label: "High" }] },
                { name: "basis", label: "Basis", required: true, multiline: true }]}
                onSubmit={(v) => act.mutateAsync({ action: "record_cra", body: v })} />}
        </Section>
        <Section title="Record a check done by hand" sub="Evidence is required">
          <ActionDialog button="Record a manual check" title="Record a manual check" submitLabel="Record" variant="outlined"
            perm={p.record_manual_check}
            fields={[{
              name: "party_id", label: "Party", required: true,
              options: d.parties.map((q) => ({ value: q.party_id, label: `${q.name} (${q.party_id})` }))
            },
            { name: "check", label: "Check", options: ["kyc", "aml", "sanctions", "idv", "adverse_media"].map((c) => ({ value: c, label: nice(c) })) },
            { name: "result", label: "Result", options: ["clear", "potential_match", "unavailable", "idv_failed"].map((c) => ({ value: c, label: nice(c) })) },
            { name: "tool_used", label: "Source or service used", required: true },
            { name: "evidence_ref", label: "Evidence reference", required: true }]}
            onSubmit={(v) => act.mutateAsync({ action: "record_manual_check", body: v })} />
        </Section>
      </Grid>
    </Grid>
  );
}

// ---------------------------------------------------------------- Financials

const BASIS: Record<string, string> = {
  audited: "audited", unaudited_accounts: "unaudited accounts", management: "management accounts",
  dealer_stated: "dealer-stated"
};

export function AnalysisTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  const md = Object.entries(st.measures_detail ?? {}) as [string, Any][];
  const recon = d.reconciliation ?? [];
  const open = recon.filter((r) => r.severity === "BLOCK" && !r.explained);
  const used = new Set((st.financial_statements ?? []).map((s: Any) => s.version_id));
  const versions: Any[] = st.financial_statement_versions ?? st.financial_statements ?? [];
  const mb = st.measures_basis ?? {};
  return (
    <Grid container spacing={2}>
      <Grid size={12}>
        <Section title="Key measures" sub={"Calculated the same way every time; definitions still to be confirmed with Credit policy"
          + (mb.latest ? ` · latest period ${mb.latest.period_end} (${BASIS[mb.latest.basis] ?? mb.latest.basis ?? "accounts"})` : "")
          + (mb.prior ? ` · prior ${mb.prior.period_end} (${BASIS[mb.prior.basis] ?? mb.prior.basis ?? "accounts"})` : "")}>
          {md.length === 0 ? <Empty>Not calculated yet.</Empty> : (
            <Grid container spacing={1.5}>{md.map(([k, v]) => (
              <Grid key={k} size={{ xs: 12, sm: 6, md: 4, lg: 3 }}>
                <Box sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5, height: "100%" }}>
                  <Typography variant="caption" color="text.secondary">{label(k)}</Typography>
                  <Typography variant="h6" sx={{ fontVariantNumeric: "tabular-nums" }}>{v.display}</Typography>
                  {(v.basis ?? []).length > 0 && <Typography variant="caption" color="text.secondary" display="block">Based on {v.basis.join(", ")}</Typography>}
                  {v.flags.map((f: string) => <Chip key={f} size="small" color="warning" variant="outlined" icon={<WarningAmberIcon />} label={plain(f)} sx={{ mt: 0.5, mr: 0.5 }} />)}
                </Box>
              </Grid>))}</Grid>)}
        </Section>
      </Grid>
      <Grid size={12}>
        <Section title="Financial checks" sub={open.length
          ? `${open.length} ${open.length === 1 ? "item needs" : "items need"} review before submission`
          : "No outstanding financial explanations"}>
          {recon.length === 0 ? <Empty>No differences found.</Empty> : (
            <Stack spacing={1.5}>{recon.map((r) => {
              const prompt = financialPrompt(r);
              const currencies = new Set(versions.filter(v => v.period_end === r.period).map(v => v.currency));
              const currency = currencies.size === 1 ? [...currencies][0] : null;
              const amount = (n: number) => n.toLocaleString("en-GB", {
                maximumFractionDigits: 10,
                ...(currency && /^[A-Z]{3}$/.test(currency) ? { style: "currency", currency, minimumFractionDigits: 0 } : {}),
              });
              const facts = r.kind === "basis" ? (
                r.values[0]?.source && <Typography variant="body2" color="text.secondary">Source: {r.values[0].source}</Typography>
              ) : (
                <TableContainer><Table size="small"><TableBody>{r.values.map((v, i) => (
                  <TableRow key={i}><TableCell>{label(financialText(v.label))}</TableCell>
                    <TableCell align="right" sx={{ fontVariantNumeric: "tabular-nums" }}>{typeof v.value === "number" ? amount(v.value) : v.value}</TableCell>
                    <TableCell><Typography variant="caption" color="text.secondary">
                      {["rules.reconcile", "CALC-007"].includes(v.source ?? "") ? "Calculated from the statement" : v.source}
                    </Typography></TableCell></TableRow>))}
                  {r.difference != null && <TableRow><TableCell><b>Difference</b></TableCell>
                    <TableCell align="right"><b>{amount(Math.abs(r.difference))}</b></TableCell>
                    <TableCell><Typography variant="caption" color="text.secondary">
                      {r.tolerance && (r.tolerance.includes("NOT CONFIGURED") ? "No tolerance set" : `Allowed difference: ${r.tolerance}`)}
                    </Typography></TableCell></TableRow>}
                </TableBody></Table></TableContainer>
              );
              return (
                <Stack key={r.key} spacing={1} sx={{ border: 1, borderColor: r.explained ? "divider" : r.severity === "BLOCK" ? "error.light" : "warning.light", borderRadius: 2, p: 1.5 }}>
                  <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                    <Chip size="small" label={nice(r.kind)} variant="outlined" />
                    <StatusChip tone={r.explained ? "success" : r.severity === "BLOCK" ? "error" : "warning"}
                      label={r.explained ? "Explained" : r.severity === "BLOCK" ? "Blocks submission" : "For information"} />
                  </Stack>
                  {!r.explained && r.severity === "BLOCK" && <Typography fontWeight={600}>{prompt.question}</Typography>}
                  <Typography variant="body2">{plain(prompt.detail)}</Typography>
                  {facts}
                  {r.explained ? <Typography variant="caption" color="success.main">Explained by {r.explained.by} on {financialText(r.explained.date)}: {r.explained.explanation}</Typography>
                    : r.severity === "BLOCK" && (
                      <Box><ActionDialog button="Explain" title={prompt.question} submitLabel="Record explanation" variant="outlined"
                        perm={p.explain_difference}
                        fields={[{ name: "explanation", label: prompt.input, required: true, multiline: true }]}
                        onSubmit={(v) => act.mutateAsync({ action: "explain_difference", body: { ...v, key: r.key, _prereq: d.prereq[`rec:${r.key}`] } })}>
                        <Typography>{plain(prompt.detail)}</Typography>
                        {facts}
                        <Box>
                          <Typography fontWeight={600}>What can you do?</Typography>
                          <Box component="ul" sx={{ pl: 2.5, my: 1, "& li": { mb: 0.75 } }}>
                            <li>{prompt.instruction} Use at least 10 characters.</li>
                            {r.review?.scenario === "request_only_borrowing"
                              ? <li>Otherwise, ask the dealer for a recent facility statement or audited accounts. Upload the evidence in Documents and run preparation again.</li>
                              : r.kind === "basis" && <li>To use audited accounts, upload them in Documents and run preparation again.</li>}
                            <li>If the figures are wrong, correct them and run preparation again.</li>
                          </Box>
                          <Typography variant="body2" color="text.secondary">To update documents or figures, cancel this dialog first.</Typography>
                        </Box>
                      </ActionDialog></Box>)}
                </Stack>
              );
            })}</Stack>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Data quality">
          {(st.financial_quality_flags ?? []).length === 0 ? <Empty>No concerns.</Empty> : st.financial_quality_flags.map((f: Any, i: number) => (
            <Alert key={i} severity="warning" sx={{ mb: 1 }}>{plain(qualityMessage(f.flag, f.action))}</Alert>))}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Borrowing">
          {(st.borrowing_profile ?? []).length === 0 ? <Empty>No facilities recorded.</Empty> : (
            <Table size="small"><TableHead><TableRow><TableCell>Facility</TableCell><TableCell align="right">Drawn (£)</TableCell><TableCell align="right">Limit (£)</TableCell><TableCell>Used</TableCell></TableRow></TableHead>
              <TableBody>{st.borrowing_profile.map((b: Any, i: number) => (
                <TableRow key={i}><TableCell>{b.lending_line}</TableCell><TableCell align="right">{fmtMoney(b.drawn)}</TableCell>
                  <TableCell align="right">{fmtMoney(b.limit)}</TableCell><TableCell>{b.utilisation}</TableCell></TableRow>))}</TableBody></Table>)}
          {st.security && <Typography variant="body2" sx={{ mt: 1 }}>Security: {st.security.description}, £{fmtMoney(st.security.value)} ({st.security.basis}, {st.security.date})</Typography>}
        </Section>
      </Grid>
      <Grid size={12}>
        <Section title="Financial statements" sub="Every version is kept; the analysis uses the most reliable one for each period">
          {versions.length === 0 ? <Empty>None recorded.</Empty> : (
            <TableContainer><Table size="small">
              <TableHead><TableRow><TableCell>Period end</TableCell><TableCell>Basis</TableCell><TableCell>Used</TableCell><TableCell>Currency</TableCell><TableCell>Source</TableCell><TableCell>Figures</TableCell></TableRow></TableHead>
              <TableBody>{versions.map((s: Any) => {
                const basis = s.basis ?? (s.audited ? "audited" : "unaudited_accounts");
                const isUsed = s.id ? used.has(s.id) : true;
                return (
                  <TableRow key={s.id ?? s.period_end} sx={{ opacity: isUsed ? 1 : 0.6 }}><TableCell>{s.period_end}{s.period_months && s.period_months !== 12 ? ` (${s.period_months} months)` : ""}</TableCell>
                    <TableCell>{basis === "audited" ? BASIS[basis] : <StatusChip tone="warning" label={BASIS[basis] ?? basis} />}</TableCell>
                    <TableCell>{isUsed ? <StatusChip tone="success" variant="outlined" label="Used" /> : "Replaced"}</TableCell>
                    <TableCell>{s.currency}</TableCell><TableCell>{s.source}</TableCell>
                    <TableCell><Typography variant="caption">{Object.entries(s.figures).map(([k, v]) =>
                      `${label(k)} ${fmtMoney(v as number)}${s.refs?.[k] ? ` [${String(s.refs[k]).split(":").slice(1).join(":")}]` : ""}`).join(" · ")}</Typography></TableCell></TableRow>);
              })}</TableBody>
            </Table></TableContainer>)}
        </Section>
      </Grid>
    </Grid>
  );
}

// ---------------------------------------------------------------- Narrative
/** An evidence reference, linked to the case document it names when there is one. */
function EvidenceRef({ d, text }: { d: CaseDetail; text: string }) {
  const doc = (d.state.documents ?? []).find((x: Any) => text.includes(x.doc_id) || text.includes(x.filename));
  if (!doc) return <Chip size="small" label={text} sx={{ mr: 0.5, mb: 0.5 }} />;
  const shown = text.replace(doc.doc_id, doc.filename);
  return <Chip size="small" component="a" clickable href={docUrl(d.sid, doc.doc_id)} target="_blank" rel="noopener noreferrer"
    icon={<OpenInNewIcon />} label={shown} sx={{ mr: 0.5, mb: 0.5 }} />;
}

export function NarrativeTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  const [editing, setEditing] = useState<Record<string, string | undefined>>({});
  const sections = Object.entries(st.sections ?? {}) as [string, Any][];
  if (!sections.length) return <Section title="Narrative"><Empty>No sections drafted yet.</Empty></Section>;
  const review = (name: string, decision: string, extra: Record<string, string> = {}) =>
    act.mutateAsync({ action: "review_section", body: { section: name, decision, ...extra, _prereq: d.prereq[`sec:${name}`] } })
      .then(() => setEditing({ ...editing, [name]: undefined }));
  return (
    <Stack spacing={2}>
      {sections.map(([name, s]) => {
        const findings = (st.critic_findings ?? []).filter((f: Any) => f.section === name);
        const ed = editing[name];
        return (
          <Section key={name} title={<>{label(name)} <Typography component="span" variant="caption" color="text.secondary">version {s.version}</Typography></>}
            action={s.reviewed ? <StatusChip tone="success" label={`Accepted by ${s.reviewed_by ?? "owner"}`} />
              : <StatusChip tone="warning" label="Drafted by the agents: needs your review" />}>
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, md: 8 }}>
                {ed !== undefined ? <TextField multiline minRows={6} fullWidth value={ed} onChange={(e) => setEditing({ ...editing, [name]: e.target.value })} />
                  : <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{s.text}</Typography>}
              </Grid>
              <Grid size={{ xs: 12, md: 4 }}>
                <Typography variant="subtitle2">Evidence relied on</Typography>
                {(s.evidence ?? []).length ? s.evidence.map((e: string) => <EvidenceRef key={e} d={d} text={e} />)
                  : <Typography variant="caption" color="error">No evidence cited: every statement must point to its evidence</Typography>}
                {findings.map((f: Any, i: number) => <Alert key={i} severity="warning" sx={{ mt: 1 }}>Reviewer agent: {plain(f.issue)}. {plain(f.required_change)}</Alert>)}
                {d.diffs[name] && (
                  <Accordion disableGutters variant="outlined" sx={{ mt: 1 }}>
                    <AccordionSummary expandIcon={<ExpandMoreIcon />}><Typography variant="body2">Changes from the previous version</Typography></AccordionSummary>
                    <AccordionDetails><Box component="pre" sx={{ fontSize: 12, overflowX: "auto", m: 0 }}>{d.diffs[name]}</Box></AccordionDetails>
                  </Accordion>)}
              </Grid>
            </Grid>
            {!s.reviewed && (p.review_section?.allowed ? (
              <Stack direction="row" spacing={1} sx={{ mt: 2 }}>
                {ed === undefined ? (<>
                  <Button variant="contained" color="success" disabled={act.isPending} onClick={() => review(name, "accept")}>Accept</Button>
                  <Button variant="outlined" onClick={() => setEditing({ ...editing, [name]: s.text })}>Amend</Button>
                  <ActionDialog button="Reject" title={`Reject ${label(name)}`} submitLabel="Reject section" variant="outlined" color="error"
                    fields={[{ name: "reason", label: "Why it is rejected, so it can be redrafted", required: true, multiline: true }]}
                    onSubmit={(v) => review(name, "reject", { reason: v.reason })}>
                    <Typography variant="body2" color="text.secondary">The section is removed from the pack and has to be drafted again.</Typography>
                  </ActionDialog></>)
                  : (<><Button variant="contained" disabled={act.isPending || !ed.trim()} onClick={() => review(name, "amend", { text: ed })}>Save amended text</Button>
                    <Button onClick={() => setEditing({ ...editing, [name]: undefined })}>Cancel</Button></>)}
              </Stack>) : <Box sx={{ mt: 1 }}><Locked button="Review" perm={p.review_section} /></Box>)}
          </Section>);
      })}
    </Stack>
  );
}

// ---------------------------------------------------------------- Request & pricing
export function RequestTab({ d }: P) {
  const st = d.state, lr = st.lending_request, act = useAct(d.sid), p = d.permissions;
  const decision = st.applicability?.activities?.request?.decision;
  const pricingTask = d.human_tasks?.find(t => t.group === "pricing");
  if (pricingTask?.status === "blocked" && pricingTask.blocked_by?.length) {
    return <Section title="Pricing & terms" sub={`Waiting on ${pricingTask.blocked_by.join(" or ")}`}>
      <Alert severity="warning" action={<GoTo sid={d.sid} tab={pricingTask.tab}>Open Checks</GoTo>}>{pricingTask.item}.</Alert>
    </Section>;
  }
  if (!lr && (decision === "CONFIRM" || decision === "CONFIRMED")) {
    const source = st.applicability.source;
    return <Section title="Review approved terms" sub={source.case_id + " / version " + source.version}>
      <KV rows={Object.entries(source.terms).map(([key, value]) => [label(key), String(value)] as [string, string])} />
      {decision === "CONFIRMED"
        ? <Alert severity="success">Confirmed by {st.terms_confirmation.by} / {st.terms_confirmation.reason}</Alert>
        : <ActionDialog button="Confirm no change" title="Confirm unchanged lending and pricing" submitLabel="Confirm"
          perm={p.confirm_terms} fields={[{ name: "reason", label: "Why there is no lending impact", required: true, multiline: true }]}
          onSubmit={(v) => act.mutateAsync({ action: "confirm_terms", body: { ...v, _prereq: d.prereq.terms } })}>
          Confirm only if facility, exposure, limit, terms and pricing are unchanged. Any change requires a fresh request and pricing approval.
        </ActionDialog>}
    </Section>;
  }
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 7 }}>
        <Section title="Lending request" sub="As proposed by the preparer">
          {!lr ? <Empty>Not recorded yet.</Empty> : <KV rows={[
            ["Facility", lr.facility_type && label(lr.facility_type)], ["Amount", lr.amount != null && `£${fmtMoney(lr.amount)}`],
            ["Current limit", lr.current_limit != null && `£${fmtMoney(lr.current_limit)}`],
            ["Purpose", lr.purpose], ["Change requested", lr.change_requested], ["Terms", lr.terms], ["Pricing", lr.pricing],
            ["Other detail", lr.type_specific_detail], ["Preparer", lr.preparer]]} />}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 5 }}>
        <Section title="Pricing and terms authorisation" sub="By a pricing authority, never by the person who prepared the request">
          {st.pricing_authorised_by ? <Alert severity="success">Authorised by {st.pricing_authorised_by}</Alert>
            : !lr ? <Empty>Waiting for the lending request.</Empty>
              : (
                <ActionDialog button="Authorise pricing and terms" title="Authorise pricing and terms" submitLabel="Authorise"
                  perm={p.authorise_pricing}
                  onSubmit={() => act.mutateAsync({ action: "authorise_pricing", body: { _prereq: d.prereq.pricing } })}>
                  <Alert severity="info">You are authorising the request as proposed by <b>{lr.preparer}</b>.</Alert>
                  <KV rows={[["Facility", lr.facility_type && label(lr.facility_type)], ["Amount", lr.amount != null && `£${fmtMoney(lr.amount)}`],
                  ["Terms", lr.terms], ["Pricing", lr.pricing],
                  ["Facility used", st.measures_detail?.utilisation_pct?.display], ["Security cover", st.measures_detail?.security_cover_x?.display]]} />
                </ActionDialog>)}
        </Section>
      </Grid>
    </Grid>
  );
}

// ---------------------------------------------------------------- Submission
export function SubmissionTab({ d }: P) {
  const st = d.state, g = d.gate, act = useAct(d.sid), p = d.permissions;
  return (
    <Stack spacing={2}>
      <Section title="Submission to Credit" sub="Only the case owner can authorise it">
        {st.submitted ? (
          <Alert severity="success">Submitted on {st.submitted.date} by {st.submitted.by}: pack version {st.submitted.pack_version}.{" "}
            <Link href={packUrl(d.sid, st.submitted.pack_version)} target="_blank" rel="noopener noreferrer">Open the pack</Link>
            <br /><Typography variant="caption">Receipt: {st.submitted.receipt} · fingerprint <code>{st.submitted.sha256.slice(0, 16)}…</code></Typography></Alert>)
          : st.submission_authorised_by ? <Alert severity="info">Authorised by {st.submission_authorised_by}. Use <b>Send to Credit</b> at the top of the page.</Alert>
            : !g ? <Empty>Run preparation first.</Empty> : (
              <Stack spacing={1.5}>
                <Stack direction="row" spacing={1} alignItems="center">
                  {g.submission_may_be_authorised ? <CheckCircleIcon color="success" /> : <ErrorIcon color="error" />}
                  <Typography>{GATE[g.result] ?? g.result}, pack {g.completeness.display} complete
                    {g.gaps.length ? ` · ${g.gaps.length} blocking item${g.gaps.length === 1 ? "" : "s"}` : ""}</Typography>
                  {g.gaps.length > 0 && <GoTo sid={d.sid} tab="gate">See what's blocking</GoTo>}
                </Stack>
                <Box><ActionDialog button="Authorise submission" title="Authorise submission to Credit" submitLabel="Authorise submission"
                  perm={p.authorise_submission} disabled={!g.submission_may_be_authorised}
                  onSubmit={() => act.mutateAsync({ action: "authorise_submission", body: { _prereq: d.prereq.submission } })}>
                  <Alert severity="info">{GATE[g.result] ?? g.result} · pack {g.completeness.display} complete · {Object.keys(st.sections ?? {}).length} narrative sections accepted.
                    The pack is stored as a version that cannot be changed when it is sent.</Alert>
                </ActionDialog></Box>
              </Stack>)}
      </Section>
      <Section title="Pack versions" sub="A version never changes once written">
        {d.packs.length === 0 ? <Empty>None yet.</Empty> : (
          <Table size="small"><TableHead><TableRow><TableCell>Version</TableCell><TableCell>Created</TableCell><TableCell>By</TableCell><TableCell>Reason</TableCell><TableCell>Fingerprint</TableCell></TableRow></TableHead>
            <TableBody>{d.packs.map((x) => (
              <TableRow key={x.id}>
                <TableCell><Link href={packUrl(d.sid, x.version)} target="_blank" rel="noopener noreferrer" underline="hover">Version {x.version}</Link></TableCell>
                <TableCell>{x.created_at.slice(0, 16).replace("T", " ")}</TableCell><TableCell>{x.created_by}</TableCell>
                <TableCell>{x.reason}</TableCell><TableCell><code>{x.sha256.slice(0, 16)}…</code></TableCell></TableRow>))}</TableBody></Table>)}
      </Section>
    </Stack>
  );
}

// ---------------------------------------------------------------- Credit
export function CreditTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 7 }}>
        <Section title="Questions from Credit" action={st.submitted && (
          <ActionDialog button="Ask a question" title="Ask the case owner a question" submitLabel="Send question" variant="outlined"
            perm={p.raise_query}
            fields={[{ name: "text", label: "Question for the case owner", required: true, multiline: true }]}
            onSubmit={(v) => act.mutateAsync({ action: "raise_query", body: v })} />)}>
          {d.queries.length === 0 ? <Empty>No questions.</Empty> : (
            <Stack spacing={1.5}>{d.queries.map((q) => (
              <Box key={q.id} sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5 }}>
                <Stack direction="row" justifyContent="space-between" spacing={1}><Typography variant="body2"><b>#{q.id}</b> {q.text}</Typography>
                  <StatusChip tone={q.status === "resolved" ? "success" : "warning"} label={nice(q.status)} /></Stack>
                <Typography variant="caption" color="text.secondary">Asked by {q.raised_by} · for {q.owner}</Typography>
                {q.status === "resolved" ? <Typography variant="body2" sx={{ mt: 0.5 }}>Answer: {q.resolution}</Typography>
                  : <ResolveQuery d={d} id={q.id} />}
              </Box>))}</Stack>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 5 }}>
        <Section title="Credit decision" sub="Recorded only by a Credit Underwriter, from Credit's own assessment">
          {st.credit_outcome ? (<Stack spacing={1}>
            <Alert severity={st.credit_outcome === "declined" ? "error" : "success"}><b>{label(st.credit_outcome)}</b>: {st.outcome_recorded_by}, {st.outcome_date}{st.credit_decision_reference ? `, reference ${st.credit_decision_reference}` : ""}</Alert>
            {(st.conditions ?? []).map((c: string, i: number) => <Typography key={i} variant="body2">Condition: {c}</Typography>)}</Stack>)
            : st.submitted ? (
              <ActionDialog button="Record decision" title="Record Credit's decision" submitLabel="Record decision"
                perm={p.record_outcome}
                fields={[{ name: "outcome", label: "Decision", options: ["approved", "approved with conditions", "declined", "referred"].map((o) => ({ value: o, label: label(o) })) },
                { name: "reference", label: "Credit's reference" }, { name: "conditions", label: "Conditions (one per line)", multiline: true }]}
                onSubmit={(v) => act.mutateAsync({ action: "record_outcome", body: v })} />)
              : <Empty>Not sent to Credit yet.</Empty>}
        </Section>
      </Grid>
    </Grid>
  );
}

function ResolveQuery({ d, id }: { d: CaseDetail; id: number }) {
  const act = useAct(d.sid);
  const [changed, setChanged] = useState(false);
  return (
    <Box sx={{ mt: 1 }}>
      <ActionDialog button="Answer" title={`Answer question #${id}`} submitLabel="Send answer" variant="outlined"
        perm={d.permissions.resolve_query}
        fields={[{ name: "resolution", label: "Answer", required: true, multiline: true }]}
        onSubmit={(v) => act.mutateAsync({ action: "resolve_query", body: { ...v, query_id: id, pack_changed: changed } })}>
        <FormControlLabel control={<Switch checked={changed} onChange={(e) => setChanged(e.target.checked)} />}
          label="The answer changed the pack (a new pack version is created)" />
      </ActionDialog>
    </Box>
  );
}

// ---------------------------------------------------------------- Handoffs
export function HandoffsTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 7 }}>
        <Section title="Post-approval handoffs" sub="Start only after Credit approves; the approved terms are passed on unchanged">
          {(st.handoffs ?? []).length === 0 ? <Empty>Handoffs start once approval is recorded and post-approval has run.</Empty> : (
            <Table size="small"><TableHead><TableRow><TableCell>Task</TableCell><TableCell>Status</TableCell><TableCell>Owner</TableCell><TableCell /></TableRow></TableHead>
              <TableBody>{st.handoffs.map((h: Any, i: number) => (
                <TableRow key={i}><TableCell>{h.task}</TableCell>
                  <TableCell><StatusChip tone={statusTone(h.status)} label={nice(h.status)} />{h.reason && <Typography variant="caption"> {h.reason}</Typography>}</TableCell>
                  <TableCell><Typography variant="caption">{h.owner}</Typography></TableCell>
                  <TableCell align="right">{!["complete", "closed"].includes(h.status) && (
                    <ActionDialog button="Update" title={`Handoff: ${h.task}`} submitLabel="Update" variant="text"
                      perm={p.update_handoff}
                      fields={[{ name: "status", label: "Status", options: ["in progress", "complete", "closed"].map((o) => ({ value: o, label: label(o) })) },
                      { name: "reason", label: "Reason (required if closed)" }]}
                      onSubmit={(v) => act.mutateAsync({ action: "update_handoff", body: { ...v, kind: "handoff", idx: i } })} />)}</TableCell></TableRow>))}</TableBody></Table>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 5 }}>
        <Section title="Conditions of approval" sub="Each needs evidence before the steps that depend on it">
          {(st.conditions_status ?? []).length === 0 ? <Empty>None.</Empty> : (
            <Stack spacing={1}>{st.conditions_status.map((c: Any, i: number) => (
              <Stack key={i} direction="row" spacing={1} alignItems="center" justifyContent="space-between">
                <Typography variant="body2">{c.condition}{c.evidence && <Typography component="span" variant="caption"> · evidence {c.evidence}</Typography>}</Typography>
                {c.status === "satisfied" ? <StatusChip tone="success" label="Satisfied" />
                  : (
                    <ActionDialog button="Mark satisfied" title={`Condition: ${c.condition}`} submitLabel="Mark satisfied" variant="outlined"
                      perm={p.update_handoff}
                      fields={[{ name: "evidence", label: "Evidence", required: true }]}
                      onSubmit={(v) => act.mutateAsync({ action: "update_handoff", body: { ...v, kind: "condition", idx: i } })} />)}
              </Stack>))}</Stack>)}
          {st.next_review && <Alert severity="info" sx={{ mt: 2 }}>Next review due <b>{st.next_review.due}</b> (every {st.next_review.cadence_months} months)</Alert>}
        </Section>
      </Grid>
    </Grid>
  );
}


// ---------------------------------------------------------------- Audit
export { default as AuditTab } from "./AuditTab";

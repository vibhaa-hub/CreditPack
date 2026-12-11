import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  Accordion, AccordionDetails, AccordionSummary, Alert, Box, Button, Chip, FormControlLabel, Grid2 as Grid,
  LinearProgress, Link, List, ListItem, ListItemText, Stack, Switch, Table, TableBody, TableCell, TableContainer, TableHead,
  TableRow, TextField, Typography
} from "@mui/material";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ErrorIcon from "@mui/icons-material/Error";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import { api, fmtMoney, label, type CaseDetail, type Party } from "../api";
import { useAct } from "../hooks";
import { useNotify } from "../notify";
import ActionDialog from "./ActionDialog";
import { Empty, KV, Section } from "./bits";
import DiscrepancyDialog from "./DiscrepancyDialog";
import { EvidenceSources, isSafeHttpUrl } from "./EvidenceSources";

type P = { d: CaseDetail };
const statusColor = (s: string) => (s === "complete" ? "success" : s === "hold" || s === "halted" ? "error" : "warning");

function Denied({ reason }: { reason?: string }) {
  return reason ? <Typography variant="caption" color="text.secondary">{reason}</Typography> : null;
}

// ---------------------------------------------------------------- Gate
export function GateTab({ d }: P) {
  const act = useAct(d.sid);
  const g = d.gate;
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, lg: 8 }}>
        <Section title={g ? <>DT-2 gate: <Box component="span" color={g.result === "PASS" ? "success.main" : g.result === "ADVISORY" ? "warning.main" : "error.main"}>{g.result}</Box></> : "DT-2 gate"}
          sub={g ? `Deciding rule ${g.deciding_rule} · ${g.mandatory_items.complete}/${g.mandatory_items.applicable} mandatory items · policy ${g.policy_version}` : undefined}>
          {!g ? <Empty>The gate runs once intake has built the checklist. Run preparation to start.</Empty> : (
            <Stack spacing={2}>
              <Box>
                <Stack direction="row" justifyContent="space-between"><Typography variant="body2">Completeness (CALC-011)</Typography>
                  <Typography variant="body2" fontWeight={600}>{g.completeness.display}</Typography></Stack>
                <LinearProgress variant="determinate" value={Math.min(100, g.completeness.value ?? 0)}
                  color={g.result === "BLOCK" ? "error" : "success"} sx={{ height: 8, borderRadius: 4, mt: 0.5 }} />
              </Box>
              {g.gaps.length === 0 ? <Alert severity="success">No blocking gaps.</Alert> : (
                <TableContainer><Table size="small">
                  <TableHead><TableRow><TableCell>Rule</TableCell><TableCell>Blocking gap</TableCell><TableCell>Corrective action</TableCell></TableRow></TableHead>
                  <TableBody>{g.gaps.map((x, i) => (
                    <TableRow key={i}><TableCell><Chip size="small" color="error" label={x.rule} /></TableCell>
                      <TableCell>{x.reason}</TableCell><TableCell>{x.action}</TableCell></TableRow>))}</TableBody>
                </Table></TableContainer>)}
              {g.advisories.length > 0 && (
                <Accordion disableGutters variant="outlined">
                  <AccordionSummary expandIcon={<ExpandMoreIcon />}><WarningAmberIcon color="warning" sx={{ mr: 1 }} />
                    {g.advisories.length} advisories (submission may proceed)</AccordionSummary>
                  <AccordionDetails><List dense>{g.advisories.map((a, i) => (
                    <ListItem key={i}><ListItemText primary={`${a.rule}: ${a.reason}`} secondary={a.action} /></ListItem>))}</List></AccordionDetails>
                </Accordion>)}
            </Stack>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, lg: 4 }}>
        <Section title="Waiting on people">
          {d.waiting.length === 0 ? <Empty>Nothing.</Empty> : (
            <List dense disablePadding>{d.waiting.map((w, i) => (
              <ListItem key={i} disableGutters><ListItemText primary={w.item} secondary={label(w.role)} /></ListItem>))}</List>)}
        </Section>
        {d.permissions.authorise_exception?.allowed && (
          <Section title="Authorised exception" sub="BR-E04: named approver and reason">
            <ActionDialog button="Record an exception" title="Authorised exception" submitLabel="Record exception" variant="outlined"
              fields={[{ name: "rule", label: "Rule (e.g. R2 or R6)", required: true },
              { name: "item", label: "Item exactly as shown (e.g. Acme Motors Ltd/kyc)", required: true },
              { name: "reason", label: "Reason", required: true, multiline: true }]}
              onSubmit={(v) => act.mutateAsync({ action: "authorise_exception", body: v })} />
          </Section>)}
      </Grid>
    </Grid>
  );
}

// ---------------------------------------------------------------- Evidence
export function EvidenceTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  const qc = useQueryClient();
  const { ok, fail } = useNotify();
  const input = useRef<HTMLInputElement>(null);
  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    const f = new FormData();
    Array.from(files).forEach((x) => f.append("files", x));
    try { ok((await api.upload(d.sid, f)).message); qc.invalidateQueries({ queryKey: ["case", d.sid] }); } catch (e) { fail(e); }
  };
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Request"><Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{d.request_text}</Typography></Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Documents" action={p.upload_document?.allowed && (<>
          <Button size="small" onClick={() => input.current?.click()}>Upload</Button>
          <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.xlsx,.csv,.txt,.eml" onChange={(e) => upload(e.target.files)} /></>)}>
          {(st.documents ?? []).length === 0 ? <Empty>No documents.</Empty> : (
            <List dense disablePadding>{st.documents.map((x: any) => (
              <ListItem key={x.doc_id} disableGutters><ListItemText primary={x.filename}
                secondary={`${x.uploaded_by} · ${x.uploaded_at} · SHA-256 ${x.sha256.slice(0, 12)}…`} /></ListItem>))}</List>)}
          {(st.unreadable_documents ?? []).map((u: any, i: number) => <Alert key={i} severity="warning" sx={{ mt: 1 }}>Unreadable: {u.filename} — {u.error}</Alert>)}
        </Section>
      </Grid>
      <Grid size={12}>
        <Section title="Information items" sub="Every item with its source and date (REQ-015)"
          action={p.record_consent?.allowed && (st.documents ?? []).length > 0 && (
            <ActionDialog button="Record consent" title="Record consent to searches" submitLabel="Record" variant="outlined"
              fields={[{ name: "doc_id", label: "Document holding the consent", required: true,
                         options: [...(st.documents ?? [])].reverse().map((x: any) => ({ value: x.doc_id, label: `${x.filename} (${x.uploaded_at})` })) },
                       { name: "consent_date", label: "Date consent was given (YYYY-MM-DD)", required: true },
                       { name: "value", label: "What was consented to (optional)" }]}
              onSubmit={(v) => act.mutateAsync({ action: "record_consent", body: v })}>
              <Typography variant="body2" color="text.secondary">REQ-012: a credit search needs the dealer's consent on file.</Typography>
            </ActionDialog>)}>
          <TableContainer><Table size="small">
            <TableHead><TableRow><TableCell>Class</TableCell><TableCell>Value</TableCell><TableCell>Source</TableCell><TableCell>As at</TableCell><TableCell>Confidence</TableCell></TableRow></TableHead>
            <TableBody>{(st.info_items ?? []).map((i: any, n: number) => (
              <TableRow key={n}><TableCell>{i.info_class}</TableCell><TableCell>{i.value}</TableCell><TableCell>{i.source} · {i.provider}</TableCell>
                <TableCell>{i.as_at}</TableCell><TableCell>{i.confidence === "low" ? <Chip size="small" color="warning" label="low — verify" /> : i.confidence}</TableCell></TableRow>))}
            </TableBody></Table></TableContainer>
          {!(st.info_items ?? []).length && <Empty>None captured yet.</Empty>}
        </Section>
      </Grid>
      <Grid size={12}>
        <Section title="External registry & credit reference"
          sub={st.registry_record?.retrieved ? `Checked ${st.registry_record.retrieved} via ${st.registry_record.provider ?? "Companies House"}` : "Populated when preparation agents query external-adapters"}
          action={p.record_credit_report?.allowed && (
            (st.documents ?? []).length === 0 ? <Typography variant="caption" color="text.secondary">Upload the credit report to record it</Typography> : (
            <ActionDialog button="Record credit report" title="Record a credit report" submitLabel="Record" variant="outlined"
              fields={[{ name: "doc_id", label: "Report document", required: true,
                         options: [...(st.documents ?? [])].reverse().map((x: any) => ({ value: x.doc_id, label: `${x.filename} (${x.uploaded_at})` })) },
                       { name: "provider", label: "Provider (e.g. Experian, Equifax)", required: true },
                       { name: "report_date", label: "Report date (YYYY-MM-DD)", required: true },
                       { name: "result", label: "Result (score, band, key findings)", required: true, multiline: true },
                       { name: "note", label: "Note (optional)" }]}
              onSubmit={(v) => act.mutateAsync({ action: "record_credit_report", body: v })}>
              <Typography variant="body2" color="text.secondary">
                REQ-092: use when no credit reference lookup is available, or to use a bureau report instead of the public-registry indicators.
                The report's own date decides whether it is still current. Upload the report under Documents first.
              </Typography>
            </ActionDialog>))}>
          {!st.registry_record && !(typeof st.credit_reference === "object" && st.credit_reference) ? <Empty>Not queried yet.</Empty> : (
            <Stack spacing={1.5}>
              {st.registry_record?.status === "not_found" && (
                <Alert severity="error">
                  Company <b>{st.registry_record.registered_number}</b> was <b>NOT FOUND</b> on {st.registry_record.provider ?? "Companies House"} ({st.registry_record.retrieved}). A blocking registry discrepancy has been raised for the case owner.
                  {isSafeHttpUrl(st.registry_record.verification_url) && (
                    <Box sx={{ mt: 0.5 }}>
                      <Link href={st.registry_record.verification_url} target="_blank" rel="noopener noreferrer" underline="hover" variant="caption" sx={{ display: "inline-flex", alignItems: "center", gap: 0.4 }}>
                        Verify on Companies House <OpenInNewIcon sx={{ fontSize: 12 }} />
                      </Link>
                    </Box>
                  )}
                </Alert>
              )}
              {st.registry_record?.status === "unavailable" && !st.registry_verification && (
                <Alert severity="warning" action={p.record_registry_verification?.allowed && (
                  (st.documents ?? []).length === 0 ? undefined : (
                  <ActionDialog button="Record registry verification" title="Record a manual registry verification" submitLabel="Record" variant="outlined"
                    fields={[{ name: "doc_id", label: "Evidence document (e.g. Companies House extract)", required: true,
                               options: [...(st.documents ?? [])].reverse().map((x: any) => ({ value: x.doc_id, label: `${x.filename} (${x.uploaded_at})` })) },
                             { name: "source", label: "Source (e.g. Companies House web service)", required: true },
                             { name: "checked_date", label: "Date checked (YYYY-MM-DD)", required: true, initial: new Date().toISOString().slice(0, 10) },
                             { name: "outcome", label: "Outcome", options: ["matches supplied details", "differences found"] },
                             { name: "details", label: "What was checked (name, number, status, directors, shareholders) and any differences", required: true, multiline: true }]}
                    onSubmit={(v) => act.mutateAsync({ action: "record_registry_verification", body: v })}>
                    <Typography variant="body2" color="text.secondary">
                      REQ-092: the registry lookup was unavailable. Check the register another way, upload the evidence under Documents, and record what you checked.
                      "differences found" keeps the case blocked until they are resolved or an exception is authorised.
                    </Typography>
                  </ActionDialog>))}>
                  {st.registry_record.provider ?? "Companies House"} lookup was <b>unavailable</b> ({st.registry_record.retrieved}) — the Onboarding Analyst must record a manual registry verification with evidence (REQ-092).
                  {(st.documents ?? []).length === 0 && " Upload the evidence under Documents first."}
                </Alert>
              )}
              {st.registry_verification && (
                <Box sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5 }}>
                  <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                    <Typography variant="body2" fontWeight={600}>Manual registry verification:</Typography>
                    <Typography variant="caption" color="text.secondary">{st.registry_verification.source}, checked {st.registry_verification.as_at}</Typography>
                    <Chip size="small" color={st.registry_verification.outcome === "differences found" ? "warning" : "success"} label={st.registry_verification.outcome} />
                    {st.registry_record?.status !== "unavailable" && <Chip size="small" variant="outlined" label="superseded by the live record" />}
                  </Stack>
                  <Typography variant="body2" sx={{ mt: 0.5, whiteSpace: "pre-wrap" }}>{st.registry_verification.details}</Typography>
                  <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.5 }}>
                    Evidence: {st.registry_verification.document?.filename} · recorded by {st.registry_verification.recorded_by} on {st.registry_verification.recorded_on}
                  </Typography>
                </Box>
              )}
              {st.registry_record?.entity && (
                <Box sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5 }}>
                  <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap sx={{ mb: 0.5 }}>
                    <Typography variant="body2" fontWeight={600}>{st.registry_record.entity.name}</Typography>
                    <Chip size="small" label={`#${st.registry_record.entity.registered_number}`} variant="outlined" />
                    <Chip size="small" color={st.registry_record.status === "active" ? "success" : "error"} label={String(st.registry_record.status ?? "unknown")} />
                    {st.registry_record.entity.legal_form && <Chip size="small" label={String(st.registry_record.entity.legal_form)} variant="outlined" />}
                    {isSafeHttpUrl(st.registry_record.verification_url) && (
                      <Link href={st.registry_record.verification_url} target="_blank" rel="noopener noreferrer" underline="hover" variant="caption" sx={{ display: "inline-flex", alignItems: "center", gap: 0.4 }}>
                        Verify on Companies House <OpenInNewIcon sx={{ fontSize: 12 }} />
                      </Link>
                    )}
                  </Stack>
                  {st.registry_record.entity.registered_address && (
                    <Typography variant="caption" color="text.secondary" display="block">Registered office: {st.registry_record.entity.registered_address}</Typography>
                  )}
                  {Array.isArray(st.registry_record.directors) && st.registry_record.directors.length > 0 && (
                    <Typography variant="caption" display="block" sx={{ mt: 0.5 }}>
                      <b>Active directors on register ({st.registry_record.directors.length}):</b> {st.registry_record.directors.join(", ")}
                    </Typography>
                  )}
                  {Array.isArray(st.registry_record.shareholders) && st.registry_record.shareholders.length > 0 && (
                    <Typography variant="caption" display="block">
                      <b>Active PSCs / shareholders on register:</b> {st.registry_record.shareholders.map((s: any) =>
                        `${s.name}${s.ownership_band ? ` (${s.ownership_band})` : s.pct != null ? ` (${s.pct}%)` : ""}`).join(", ")}
                    </Typography>
                  )}
                  {st.registry_record.charges && typeof st.registry_record.charges === "object" && (
                    <Typography variant="caption" color="text.secondary" display="block">
                      Charges: {st.registry_record.charges.total} total ({st.registry_record.charges.outstanding} outstanding, {st.registry_record.charges.satisfied} satisfied) · Insolvency history: {st.registry_record.has_insolvency_history ? "YES" : "none"}
                    </Typography>
                  )}
                </Box>
              )}
              {typeof st.credit_reference === "object" && st.credit_reference?.basis === "manual_report" && (
                <Box sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5 }}>
                  <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                    <Typography variant="body2" fontWeight={600}>Credit report:</Typography>
                    <Typography variant="caption" color="text.secondary">{st.credit_reference.provider}, dated {st.credit_reference.as_at}</Typography>
                    <Chip size="small" variant="outlined" label="recorded manually" />
                  </Stack>
                  <Typography variant="body2" sx={{ mt: 0.5, whiteSpace: "pre-wrap" }}>{st.credit_reference.result}</Typography>
                  {st.credit_reference.note && <Typography variant="caption" display="block">{st.credit_reference.note}</Typography>}
                  <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.5 }}>
                    Report: {st.credit_reference.document?.filename} · recorded by {st.credit_reference.recorded_by} on {st.credit_reference.retrieved}
                  </Typography>
                </Box>
              )}
              {typeof st.credit_reference === "object" && st.credit_reference !== null && st.credit_reference.basis !== "manual_report" && (
                <Box sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5 }}>
                  <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                    <Typography variant="body2" fontWeight={600}>Credit check:</Typography>
                    <Typography variant="caption" color="text.secondary">{st.credit_reference.provider}</Typography>
                    {typeof st.credit_reference.risk_band === "string" && (
                      <Chip size="small" color={st.credit_reference.risk_band === "low_public_risk" ? "success" : st.credit_reference.risk_band === "elevated_public_risk" ? "warning" : "error"}
                        label={st.credit_reference.risk_band.replace(/_/g, " ")} />
                    )}
                  </Stack>
                  <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 0.5 }}>
                    Accounts overdue: {st.credit_reference.accounts_overdue ? "YES" : "no"} · Confirmation statement overdue: {st.credit_reference.confirmation_statement_overdue ? "YES" : "no"} · Outstanding charges: {st.credit_reference.charges_outstanding ?? "—"} · Retrieved: {st.credit_reference.retrieved ?? st.credit_reference.as_at}
                  </Typography>
                  <EvidenceSources items={st.credit_reference.evidence_items} compact />
                </Box>
              )}
            </Stack>
          )}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Parties" sub="Each party is identified by its ID; two parties can share a name">
          {(d.parties ?? []).length <= 1 ? <Empty>None recorded.</Empty> : (
            <TableContainer><Table size="small"><TableHead><TableRow><TableCell>ID</TableCell><TableCell>Name</TableCell><TableCell>Roles</TableCell>
              <TableCell>%</TableCell><TableCell>Identifiers</TableCell></TableRow></TableHead>
              <TableBody>{d.parties.map((x) => (
                <TableRow key={x.party_id} sx={{ opacity: x.dismissed ? 0.55 : 1 }}>
                  <TableCell><b>{x.party_id}</b></TableCell>
                  <TableCell>
                    <Stack direction="row" spacing={0.5} alignItems="center" flexWrap="wrap" useFlexGap>
                      <span>{x.name}</span>
                      {x.source === "Companies House" && <Chip size="small" variant="outlined" color="info" label="CH registry" />}
                      {x.dismissed && <Chip size="small" label="dismissed" />}
                      {!x.dismissed && x.name_resolved === false && <Chip size="small" color="warning" label="name unresolved · sanctions held" />}
                    </Stack>
                    {Array.isArray(x.aliases) && x.aliases.length > 0 && (
                      <Typography variant="caption" color="text.secondary" display="block">
                        Dealer-supplied alias: {x.aliases.join(", ")}
                      </Typography>
                    )}
                  </TableCell>
                  <TableCell>{x.roles.join(", ")}{!x.individual && x.party_id !== "P-0" && " (corporate)"}</TableCell><TableCell>{x.pct ?? ""}</TableCell>
                  <TableCell><Typography variant="caption">{identifiers(x) || <i>none: identity rests on the name</i>}</Typography></TableCell></TableRow>))}</TableBody></Table></TableContainer>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Possible duplicate parties" sub="Same name, nothing to tell them apart. Only the case owner decides.">
          {(st.possible_duplicates ?? []).length === 0 ? <Empty>None.</Empty> : (
            <Stack spacing={1.5}>{st.possible_duplicates.map((x: any, i: number) => {
              const both = (x.party_ids as string[]).map((id) => d.parties.find((q) => q.party_id === id));
              return (
                <Box key={x.id}>
                  <Typography variant="body2"><b>{x.party_ids.join(" and ")}</b> share the name <i>{x.name}</i></Typography>
                  {x.resolved_by ? <Typography variant="caption" color="success.main">{x.outcome === "merge" ? "Merged" : "Different people"} — {x.resolved_by}: {x.reason}</Typography>
                    : p.resolve_duplicate_party?.allowed ? (
                      <ActionDialog button="Resolve" title={`Possible duplicate: ${x.party_ids.join(" / ")}`} submitLabel="Record decision" variant="outlined"
                        fields={[{
                          name: "outcome", label: "Decision", options: [{ value: "distinct", label: "Different people: keep both" },
                          { value: "merge", label: "Same person: merge into the lower ID" }]
                        },
                        { name: "reason", label: "Reason (evidence relied on)", required: true, multiline: true }]}
                        onSubmit={(v) => act.mutateAsync({ action: "resolve_duplicate_party", body: { ...v, idx: i, _prereq: d.prereq[`dup:${i}`] } })}>
                        {both.map((q, n) => q && (
                          <Alert key={n} severity="info"><b>{q.name} ({q.party_id})</b> — {q.roles.join(", ")}. {identifiers(q) || "No identifiers."}
                            {" "}Checks: {(st.checks ?? []).filter((c: any) => c.party_id === q.party_id).map((c: any) => `${c.check} ${c.result}`).join(", ") || "none"}.</Alert>))}
                      </ActionDialog>) : <Denied reason={p.resolve_duplicate_party?.reason} />}
                </Box>);
            })}</Stack>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Registry discrepancies"
          sub={st.registry_record?.status === "not_found" ? `Company NOT FOUND on ${st.registry_record.provider ?? "Companies House"} (${st.registry_record.retrieved})`
            : st.registry_record?.status === "unavailable" ? `${st.registry_record.provider ?? "Companies House"} unavailable (${st.registry_record.retrieved})`
              : st.registry_record?.retrieved ? `${st.registry_record.provider ?? "Companies House"} record retrieved ${st.registry_record.retrieved}` : undefined}>
          {(st.registry_discrepancies ?? []).length === 0 ? (
            st.registry_record?.status === "unavailable"
              ? <Alert severity="warning">Registry comparison could not run because the registry lookup was unavailable.</Alert>
              : <Empty>None.</Empty>
          ) : (
            <Stack spacing={1.5}>{st.registry_discrepancies.map((x: any, i: number) => (
              <Box key={i}>
                <Typography variant="body2">
                  <b>{x.field}</b>{x.party_id && ` (${x.party_id})`}{x.registry_party_id && ` [added as ${x.registry_party_id}]`}: {x.issue} — supplied <i>{x.supplied ?? "—"}</i>, registry <i>{x.registry ?? "—"}</i>{x.officer_id && ` (officer ${x.officer_id})`}
                </Typography>
                {x.resolved_by ? (
                  <Typography variant="caption" color="success.main">
                    Resolved by {x.resolved_by}{x.resolution_mode ? ` (${x.resolution_mode})` : ""}: {x.resolution}
                    {Array.isArray(x.auto_screened) && x.auto_screened.length > 0 && ` · Auto-screened ${x.auto_screened.join(", ")}`}
                  </Typography>
                ) : p.resolve_discrepancy?.allowed ? (
                  <Box sx={{ mt: 0.5 }}>
                    <DiscrepancyDialog
                      discrepancy={x}
                      party={x.party_id ? d.parties.find((q) => q.party_id === x.party_id) : undefined}
                      verificationUrl={st.registry_record?.verification_url}
                      providerName={st.registry_record?.provider}
                      onSubmit={(payload) => act.mutateAsync({ action: "resolve_discrepancy", body: { ...payload, idx: i, _prereq: d.prereq[`disc:${i}`] } })}
                    />
                  </Box>
                ) : <Denied reason={p.resolve_discrepancy?.reason} />}
              </Box>))}</Stack>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Information requests">
          {(st.info_requests ?? []).length === 0 ? <Empty>None.</Empty> : (
            <Table size="small"><TableHead><TableRow><TableCell>Item</TableCell><TableCell>Recipient</TableCell><TableCell>Due</TableCell><TableCell>Status</TableCell></TableRow></TableHead>
              <TableBody>{st.info_requests.map((r: any) => (
                <TableRow key={r.id}><TableCell>{r.item}</TableCell><TableCell>{r.recipient}</TableCell><TableCell>{r.due}</TableCell><TableCell>{r.status}</TableCell></TableRow>))}</TableBody></Table>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Notes" action={p.add_note?.allowed && (
          <ActionDialog button="Add note" title="Meeting or call note" submitLabel="Add note" variant="text"
            fields={[{ name: "text", label: "Note", required: true, multiline: true }, { name: "participants", label: "Participants (comma separated)" }]}
            onSubmit={(v) => act.mutateAsync({ action: "add_note", body: v })} />)}>
          {(st.notes ?? []).length === 0 ? <Empty>No notes.</Empty> : st.notes.map((n: any, i: number) => (
            <Typography key={i} variant="body2" sx={{ mb: 1 }}><b>{n.date}</b> {n.author}: {n.text}</Typography>))}
        </Section>
      </Grid>
    </Grid>
  );
}

/** "Name (P-n)" for any record that carries a party ID (hits, dispositions). */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
function partyLabel(x: any): string { return `${x.party_name ?? x.party ?? "?"} (${x.party_id ?? "no ID"})`; }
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
        <Section title="Check register" sub="Every mandatory party × check from the DT-1 checklist">
          {!d.gate ? <Empty>Run preparation first.</Empty> : (
            <TableContainer><Table size="small">
              <TableHead><TableRow><TableCell>Party</TableCell><TableCell>Check</TableCell><TableCell>Status</TableCell><TableCell>Reason / Evidence</TableCell></TableRow></TableHead>
              <TableBody>{d.gate.check_register.map((c, i) => (
                <TableRow key={i}><TableCell>{c.party_id === "relationship" ? c.party : `${c.party} (${c.party_id})`}</TableCell><TableCell>{c.check}</TableCell>
                  <TableCell>
                    <Stack direction="row" spacing={0.5} alignItems="center" flexWrap="wrap" useFlexGap>
                      <Chip size="small" color={statusColor(c.status)} label={c.status + (c.manual ? " · manual" : "")} />
                      {c.list_version && <Chip size="small" variant="outlined" label={String(c.list_version)} />}
                    </Stack>
                  </TableCell>
                  <TableCell>
                    {c.reason && <Typography variant="caption" display="block">{c.reason}</Typography>}
                    {c.tool_used && (
                      <Typography variant="caption" color="text.secondary" display="block">
                        <b>{String(c.tool_used)}</b>{c.check_date ? ` · ${String(c.check_date)}` : ""}
                      </Typography>
                    )}
                    <EvidenceSources
                      items={c.evidence_items}
                      sourcesSearched={c.sources_searched}
                      fallbackText={c.evidence_ref ? String(c.evidence_ref) : null}
                      compact
                    />
                  </TableCell></TableRow>))}</TableBody>
            </Table></TableContainer>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, lg: 5 }}>
        <Section title="Hits awaiting disposition" sub="Only a Financial Crime Analyst can disposition. The agent never clears a hit.">
          {(st.hits_open ?? []).length === 0 ? <Empty>None open.</Empty> : (
            <Stack spacing={1.5}>{st.hits_open.map((h: any, i: number) => (
              <Alert key={i} severity="error" action={p.disposition_hit?.allowed && (
                <ActionDialog button="Disposition" title={`Disposition: ${partyLabel(h)} / ${h.check}`} submitLabel="Record disposition" color="error"
                  fields={[{ name: "disposition", label: "Disposition", options: ["false positive", "true match"] },
                  { name: "rationale", label: "Rationale", required: true, multiline: true }]}
                  onSubmit={(v) => act.mutateAsync({ action: "disposition_hit", body: { ...v, idx: i, _prereq: d.prereq[`hit:${i}`] } })}>
                  <Alert severity="warning">
                    {h.result} for <b>{partyLabel(h)}</b> ({h.check}). {identifiers(d.parties.find((q) => q.party_id === h.party_id)) || "No identifiers on file."}
                    {" "}A true match halts the case and is escalated; do not tell the dealer (LR-02).
                  </Alert>
                  <Box sx={{ border: 1, borderColor: "divider", borderRadius: 1.5, p: 1.25 }}>
                    <Typography variant="caption" fontWeight={600} display="block">Verification sources &amp; evidence</Typography>
                    <EvidenceSources items={h.evidence_items} sourcesSearched={h.sources_searched} fallbackText={h.evidence_ref ?? "—"} />
                  </Box>
                </ActionDialog>)}>
                <Typography variant="body2"><b>{h.result}</b> — {partyLabel(h)} / {h.check}</Typography>
                <EvidenceSources items={h.evidence_items} sourcesSearched={h.sources_searched} fallbackText={h.evidence_ref} compact />
              </Alert>))}</Stack>)}
          {(st.hit_dispositions ?? []).map((x: any, i: number) => (
            <Typography key={i} variant="caption" display="block" sx={{ mt: 1 }}>{partyLabel(x)}/{x.check}: <b>{x.disposition}</b> by {x.by} — {x.rationale}</Typography>))}
        </Section>
        <Section title="Customer Risk Assessment">
          {st.cra_recorded_by ? (<Stack spacing={0.5}><Typography color="success.main"><CheckCircleIcon fontSize="small" sx={{ verticalAlign: "middle", mr: 0.5 }} />
            {st.cra?.outcome} — recorded by {st.cra_recorded_by}</Typography>{st.cra && <Typography variant="body2">{st.cra.basis}</Typography>}</Stack>)
            : p.record_cra?.allowed ? (
              <ActionDialog button="Record CRA" title="Customer Risk Assessment" submitLabel="Record CRA"
                fields={[{ name: "outcome", label: "Outcome", options: ["low", "medium", "high"] }, { name: "basis", label: "Basis", required: true, multiline: true }]}
                onSubmit={(v) => act.mutateAsync({ action: "record_cra", body: v })} />)
              : <Empty>Awaiting the assessor.</Empty>}
        </Section>
        {p.record_manual_check?.allowed && (
          <Section title="Manual check" sub="REQ-035 / REQ-092: evidence is mandatory">
            <ActionDialog button="Record a manual check" title="Record a manual check" submitLabel="Record" variant="outlined"
              fields={[{
                name: "party_id", label: "Party", required: true,
                options: d.parties.map((q) => ({ value: q.party_id, label: `${q.name} (${q.party_id})` }))
              },
              { name: "check", label: "Check", options: ["kyc", "aml", "sanctions", "idv", "adverse_media"] },
              { name: "result", label: "Result", options: ["clear", "potential_match", "unavailable", "idv_failed"] },
              { name: "tool_used", label: "Source or tool used", required: true },
              { name: "evidence_ref", label: "Evidence reference", required: true }]}
              onSubmit={(v) => act.mutateAsync({ action: "record_manual_check", body: v })} />
          </Section>)}
      </Grid>
    </Grid>
  );
}

// ---------------------------------------------------------------- Analysis
const fmtVal = (v: number | string) => (typeof v === "number" ? fmtMoney(v) : v);
const BASIS: Record<string, string> = {
  audited: "audited", unaudited_accounts: "unaudited accounts", management: "management accounts",
  dealer_stated: "dealer-stated"
};

export function AnalysisTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  const md = Object.entries(st.measures_detail ?? {}) as [string, any][];
  const recon = d.reconciliation ?? [];
  const open = recon.filter((r) => r.severity === "BLOCK" && !r.explained);
  const used = new Set((st.financial_statements ?? []).map((s: any) => s.version_id));
  const versions: any[] = st.financial_statement_versions ?? st.financial_statements ?? [];
  const mb = st.measures_basis ?? {};
  return (
    <Grid container spacing={2}>
      <Grid size={12}>
        <Section title="Measures" sub={"Deterministic BA pack section N definitions; confirm against Credit policy (OQ-04, OQ-09)"
          + (mb.latest ? ` · latest period ${mb.latest.period_end} (${BASIS[mb.latest.basis] ?? mb.latest.basis ?? "accounts"})` : "")
          + (mb.prior ? ` · prior ${mb.prior.period_end} (${BASIS[mb.prior.basis] ?? mb.prior.basis ?? "accounts"})` : "")}>
          {md.length === 0 ? <Empty>Not calculated yet.</Empty> : (
            <Grid container spacing={1.5}>{md.map(([k, v]) => (
              <Grid key={k} size={{ xs: 12, sm: 6, md: 4, lg: 3 }}>
                <Box sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5, height: "100%" }}>
                  <Typography variant="caption" color="text.secondary">{v.calc} · {label(k)}</Typography>
                  <Typography variant="h6" sx={{ fontVariantNumeric: "tabular-nums" }}>{v.display}</Typography>
                  {(v.basis ?? []).length > 0 && <Typography variant="caption" color="text.secondary" display="block">Based on {v.basis.join(", ")}</Typography>}
                  {v.flags.map((f: string) => <Chip key={f} size="small" color="warning" variant="outlined" label={f} sx={{ mt: 0.5, mr: 0.5 }} />)}
                </Box>
              </Grid>))}</Grid>)}
        </Section>
      </Grid>
      <Grid size={12}>
        <Section title="Reconciliation" sub={recon.length === 0 ? "Figures checked against each other: totals, opening vs closing, versions, documents"
          : `${open.length} difference(s) to correct or explain before submission (DT-2 R5) · ${recon.length} item(s) in all`}>
          {recon.length === 0 ? <Empty>No differences found.</Empty> : (
            <Stack spacing={1.5}>{recon.map((r) => (
              <Box key={r.key} sx={{ border: 1, borderColor: r.explained ? "divider" : r.severity === "BLOCK" ? "error.light" : "warning.light", borderRadius: 2, p: 1.5 }}>
                <Stack direction="row" spacing={1} alignItems="center" sx={{ mb: 0.5 }}>
                  <Chip size="small" label={r.kind.replace("_", " ")} variant="outlined" />
                  <Chip size="small" label={r.explained ? "explained" : r.severity === "BLOCK" ? "blocks" : "advisory"}
                    color={r.explained ? "success" : r.severity === "BLOCK" ? "error" : "warning"} />
                  <Typography variant="body2" fontWeight={600}>{r.description}</Typography>
                </Stack>
                <Table size="small"><TableBody>{r.values.map((v, i) => (
                  <TableRow key={i}><TableCell>{v.label}</TableCell><TableCell align="right" sx={{ fontVariantNumeric: "tabular-nums" }}>{fmtVal(v.value)}</TableCell>
                    <TableCell><Typography variant="caption" color="text.secondary">{v.source}</Typography></TableCell></TableRow>))}
                  {r.difference !== null && <TableRow><TableCell><b>Difference</b></TableCell><TableCell align="right"><b>{fmtMoney(r.difference)}</b></TableCell>
                    <TableCell><Typography variant="caption" color="text.secondary">tolerance {r.tolerance ?? "—"}</Typography></TableCell></TableRow>}
                </TableBody></Table>
                {r.explained ? <Typography variant="caption" color="success.main">Explained by {r.explained.by} on {r.explained.date}: {r.explained.explanation}</Typography>
                  : r.severity === "BLOCK" && (p.explain_difference?.allowed ? (
                    <Box sx={{ mt: 1 }}><ActionDialog button="Explain" title="Explain financial difference" submitLabel="Record explanation" variant="outlined"
                      fields={[{ name: "explanation", label: "Why the figures differ, or why they are acceptable", required: true, multiline: true }]}
                      onSubmit={(v) => act.mutateAsync({ action: "explain_difference", body: { ...v, key: r.key, _prereq: d.prereq[`rec:${r.key}`] } })}>
                      <Alert severity="warning">{r.description}. {r.action}. If the figures are wrong, correct them and run preparation again instead.</Alert>
                      <Box sx={{ border: 1, borderColor: "divider", borderRadius: 1.5, p: 1 }}>
                        <Typography variant="caption" fontWeight={600} display="block" sx={{ mb: 0.5 }}>Captured figures &amp; source citations</Typography>
                        <Table size="small"><TableBody>{r.values.map((v, vi) => (
                          <TableRow key={vi}><TableCell>{v.label}</TableCell><TableCell align="right" sx={{ fontVariantNumeric: "tabular-nums" }}>{fmtVal(v.value)}</TableCell>
                            <TableCell><Typography variant="caption" color="text.secondary">{v.source ?? "—"}</Typography></TableCell></TableRow>))}</TableBody></Table>
                      </Box>
                    </ActionDialog></Box>) : <Denied reason={p.explain_difference?.reason} />)}
              </Box>))}</Stack>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Data quality flags">
          {(st.financial_quality_flags ?? []).length === 0 ? <Empty>None.</Empty> : st.financial_quality_flags.map((f: any, i: number) => (
            <Alert key={i} severity="warning" sx={{ mb: 1 }}>{f.flag} — {f.action}</Alert>))}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 6 }}>
        <Section title="Borrowing profile">
          {(st.borrowing_profile ?? []).length === 0 ? <Empty>No facilities recorded.</Empty> : (
            <Table size="small"><TableHead><TableRow><TableCell>Line</TableCell><TableCell align="right">Drawn</TableCell><TableCell align="right">Limit</TableCell><TableCell>Utilisation</TableCell></TableRow></TableHead>
              <TableBody>{st.borrowing_profile.map((b: any, i: number) => (
                <TableRow key={i}><TableCell>{b.lending_line}</TableCell><TableCell align="right">{fmtMoney(b.drawn)}</TableCell>
                  <TableCell align="right">{fmtMoney(b.limit)}</TableCell><TableCell>{b.utilisation}</TableCell></TableRow>))}</TableBody></Table>)}
          {st.security && <Typography variant="body2" sx={{ mt: 1 }}>Security: {st.security.description}, {fmtMoney(st.security.value)} ({st.security.basis}, {st.security.date})</Typography>}
        </Section>
      </Grid>
      <Grid size={12}>
        <Section title="Financial statements" sub="Every version is kept; the analysis uses the best basis per period (policy financial_basis_precedence)">
          {versions.length === 0 ? <Empty>None recorded.</Empty> : (
            <TableContainer><Table size="small">
              <TableHead><TableRow><TableCell>Period end</TableCell><TableCell>Basis</TableCell><TableCell>Used</TableCell><TableCell>Currency</TableCell><TableCell>Source</TableCell><TableCell>Figures</TableCell></TableRow></TableHead>
              <TableBody>{versions.map((s: any) => {
                const basis = s.basis ?? (s.audited ? "audited" : "unaudited_accounts");
                const isUsed = s.id ? used.has(s.id) : true;
                return (
                  <TableRow key={s.id ?? s.period_end} sx={{ opacity: isUsed ? 1 : 0.6 }}><TableCell>{s.period_end}{s.period_months && s.period_months !== 12 ? ` (${s.period_months} months)` : ""}</TableCell>
                    <TableCell>{basis === "audited" ? BASIS[basis] : <Chip size="small" color="warning" label={BASIS[basis] ?? basis} />}</TableCell>
                    <TableCell>{isUsed ? <Chip size="small" color="success" variant="outlined" label="used" /> : "superseded"}</TableCell>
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
export function NarrativeTab({ d }: P) {
  const st = d.state, act = useAct(d.sid), p = d.permissions;
  const [editing, setEditing] = useState<Record<string, string | undefined>>({});
  const sections = Object.entries(st.sections ?? {}) as [string, any][];
  if (!sections.length) return <Section title="Narrative"><Empty>No sections drafted yet.</Empty></Section>;
  const review = (name: string, decision: string, text?: string) =>
    act.mutateAsync({ action: "review_section", body: { section: name, decision, text, _prereq: d.prereq[`sec:${name}`] } })
      .then(() => setEditing({ ...editing, [name]: undefined }));
  return (
    <Stack spacing={2}>
      {sections.map(([name, s]) => {
        const findings = (st.critic_findings ?? []).filter((f: any) => f.section === name);
        const ed = editing[name];
        return (
          <Section key={name} title={<>{label(name)} <Typography component="span" variant="caption" color="text.secondary">v{s.version}</Typography></>}
            action={s.reviewed ? <Chip color="success" size="small" icon={<CheckCircleIcon />} label={`Accepted by ${s.reviewed_by ?? "owner"}`} />
              : <Chip color="warning" size="small" icon={<WarningAmberIcon />} label="Non-human draft — needs review" />}>
            <Grid container spacing={2}>
              <Grid size={{ xs: 12, md: 8 }}>
                {ed !== undefined ? <TextField multiline minRows={6} fullWidth value={ed} onChange={(e) => setEditing({ ...editing, [name]: e.target.value })} />
                  : <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>{s.text}</Typography>}
              </Grid>
              <Grid size={{ xs: 12, md: 4 }}>
                <Typography variant="subtitle2">Evidence cited</Typography>
                {(s.evidence ?? []).length ? s.evidence.map((e: string) => <Chip key={e} size="small" label={e} sx={{ mr: 0.5, mb: 0.5 }} />)
                  : <Typography variant="caption" color="error">None cited (ARCH-G08)</Typography>}
                {findings.map((f: any, i: number) => <Alert key={i} severity="warning" sx={{ mt: 1 }}>Critic: {f.issue} — {f.required_change}</Alert>)}
                {d.diffs[name] && (
                  <Accordion disableGutters variant="outlined" sx={{ mt: 1 }}>
                    <AccordionSummary expandIcon={<ExpandMoreIcon />}><Typography variant="body2">Changes from previous version</Typography></AccordionSummary>
                    <AccordionDetails><Box component="pre" sx={{ fontSize: 12, overflowX: "auto", m: 0 }}>{d.diffs[name]}</Box></AccordionDetails>
                  </Accordion>)}
              </Grid>
            </Grid>
            {!s.reviewed && (p.review_section?.allowed ? (
              <Stack direction="row" spacing={1} sx={{ mt: 2 }}>
                {ed === undefined ? (<>
                  <Button variant="contained" color="success" disabled={act.isPending} onClick={() => review(name, "accept")}>Accept</Button>
                  <Button variant="outlined" onClick={() => setEditing({ ...editing, [name]: s.text })}>Amend</Button>
                  <Button variant="outlined" color="error" disabled={act.isPending} onClick={() => review(name, "reject")}>Reject</Button></>)
                  : (<><Button variant="contained" disabled={act.isPending || !ed.trim()} onClick={() => review(name, "amend", ed)}>Save amended text</Button>
                    <Button onClick={() => setEditing({ ...editing, [name]: undefined })}>Cancel</Button></>)}
              </Stack>) : <Box sx={{ mt: 1 }}><Denied reason={p.review_section?.reason} /></Box>)}
          </Section>);
      })}
    </Stack>
  );
}

// ---------------------------------------------------------------- Request & pricing
export function RequestTab({ d }: P) {
  const st = d.state, lr = st.lending_request, act = useAct(d.sid), p = d.permissions;
  return (
    <Grid container spacing={2}>
      <Grid size={{ xs: 12, md: 7 }}>
        <Section title="Lending request" sub="As proposed by the preparer (REQ-055..059)">
          {!lr ? <Empty>Not recorded yet.</Empty> : <KV rows={[
            ["Facility", lr.facility_type], ["Amount", fmtMoney(lr.amount)], ["Current limit", fmtMoney(lr.current_limit)],
            ["Purpose", lr.purpose], ["Change requested", lr.change_requested], ["Terms", lr.terms], ["Pricing", lr.pricing],
            ["Type-specific detail", lr.type_specific_detail], ["Preparer", lr.preparer]]} />}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 5 }}>
        <Section title="Pricing and terms authorisation" sub="Pricing authority only, never the preparer (BR-E02)">
          {st.pricing_authorised_by ? <Alert severity="success">Authorised by {st.pricing_authorised_by}</Alert>
            : !lr ? <Empty>Waiting for the lending request.</Empty>
              : p.authorise_pricing?.allowed ? (
                <ActionDialog button="Authorise pricing and terms" title="Authorise pricing and terms" submitLabel="Authorise"
                  onSubmit={() => act.mutateAsync({ action: "authorise_pricing", body: { _prereq: d.prereq.pricing } })}>
                  <Alert severity="info">You are authorising the request as proposed by <b>{lr.preparer}</b>.</Alert>
                  <KV rows={[["Facility", lr.facility_type], ["Amount", fmtMoney(lr.amount)], ["Terms", lr.terms], ["Pricing", lr.pricing],
                  ["Utilisation", st.measures_detail?.utilisation_pct?.display], ["Security cover", st.measures_detail?.security_cover_x?.display]]} />
                </ActionDialog>)
                : <><Empty>Awaiting the pricing authority.</Empty><Denied reason={p.authorise_pricing?.reason} /></>}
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
      <Section title="Submission to Credit" sub="Only the accountable case owner authorises (BR-E01)">
        {st.submitted ? (
          <Alert severity="success">Submitted {st.submitted.date} by {st.submitted.by} — pack version {st.submitted.pack_version},
            fingerprint <code>{st.submitted.sha256.slice(0, 16)}…</code><br /><Typography variant="caption">{st.submitted.receipt}</Typography></Alert>)
          : st.submission_authorised_by ? <Alert severity="info">Authorised by {st.submission_authorised_by}. Use <b>Run submission</b> above to transmit.</Alert>
            : !g ? <Empty>Run preparation first.</Empty> : (
              <Stack spacing={1.5}>
                <Stack direction="row" spacing={1} alignItems="center">
                  {g.submission_may_be_authorised ? <CheckCircleIcon color="success" /> : <ErrorIcon color="error" />}
                  <Typography>Gate <b>{g.result}</b>, completeness {g.completeness.display}{g.gaps.length ? ` — ${g.gaps.length} blocking gap(s) on the Gate tab` : ""}</Typography>
                </Stack>
                {p.authorise_submission?.allowed ? (
                  <Box><ActionDialog button="Authorise submission" title="Authorise submission to Credit" submitLabel="Authorise submission"
                    disabled={!g.submission_may_be_authorised}
                    onSubmit={() => act.mutateAsync({ action: "authorise_submission", body: { _prereq: d.prereq.submission } })}>
                    <Alert severity="info">Gate {g.result} · completeness {g.completeness.display} · {Object.keys(st.sections ?? {}).length} accepted sections.
                      The pack will be stored as an unalterable version when transmitted.</Alert>
                  </ActionDialog></Box>) : <Denied reason={p.authorise_submission?.reason} />}
              </Stack>)}
      </Section>
      <Section title="Pack versions" sub="Immutable once written (REQ-064)">
        {d.packs.length === 0 ? <Empty>None yet.</Empty> : (
          <Table size="small"><TableHead><TableRow><TableCell>Version</TableCell><TableCell>Created</TableCell><TableCell>By</TableCell><TableCell>Reason</TableCell><TableCell>SHA-256</TableCell></TableRow></TableHead>
            <TableBody>{d.packs.map((x) => (
              <TableRow key={x.id}><TableCell>{x.version}</TableCell><TableCell>{x.created_at.slice(0, 19)}</TableCell><TableCell>{x.created_by}</TableCell>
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
        <Section title="Credit queries" action={p.raise_query?.allowed && st.submitted && (
          <ActionDialog button="Raise query" title="Raise a Credit query" submitLabel="Raise query" variant="outlined"
            fields={[{ name: "text", label: "Query for the case owner", required: true, multiline: true }]}
            onSubmit={(v) => act.mutateAsync({ action: "raise_query", body: v })} />)}>
          {d.queries.length === 0 ? <Empty>No queries.</Empty> : (
            <Stack spacing={1.5}>{d.queries.map((q) => (
              <Box key={q.id} sx={{ border: 1, borderColor: "divider", borderRadius: 2, p: 1.5 }}>
                <Stack direction="row" justifyContent="space-between"><Typography variant="body2"><b>#{q.id}</b> {q.text}</Typography>
                  <Chip size="small" color={q.status === "resolved" ? "success" : "warning"} label={q.status} /></Stack>
                <Typography variant="caption" color="text.secondary">Raised by {q.raised_by} · owner {q.owner}</Typography>
                {q.status === "resolved" ? <Typography variant="body2" sx={{ mt: 0.5 }}>Resolution: {q.resolution}</Typography>
                  : p.resolve_query?.allowed && <ResolveQuery sid={d.sid} id={q.id} />}
              </Box>))}</Stack>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 5 }}>
        <Section title="Credit outcome" sub="Recorded only by a Credit Underwriter, from Credit's own assessment">
          {st.credit_outcome ? (<Stack spacing={1}>
            <Alert severity={st.credit_outcome === "declined" ? "error" : "success"}><b>{st.credit_outcome}</b> — {st.outcome_recorded_by}, {st.outcome_date}{st.credit_decision_reference ? `, ref ${st.credit_decision_reference}` : ""}</Alert>
            {(st.conditions ?? []).map((c: string, i: number) => <Typography key={i} variant="body2">Condition: {c}</Typography>)}</Stack>)
            : p.record_outcome?.allowed && st.submitted ? (
              <ActionDialog button="Record outcome" title="Record Credit outcome" submitLabel="Record outcome"
                fields={[{ name: "outcome", label: "Outcome", options: ["approved", "approved with conditions", "declined", "referred"] },
                { name: "reference", label: "Credit reference" }, { name: "conditions", label: "Conditions (one per line)", multiline: true }]}
                onSubmit={(v) => act.mutateAsync({ action: "record_outcome", body: v })} />)
              : <Empty>{st.submitted ? "Awaiting Credit." : "Not submitted yet."}</Empty>}
        </Section>
      </Grid>
    </Grid>
  );
}

function ResolveQuery({ sid, id }: { sid: string; id: number }) {
  const act = useAct(sid);
  const [changed, setChanged] = useState(false);
  return (
    <Box sx={{ mt: 1 }}>
      <ActionDialog button="Resolve" title={`Resolve query #${id}`} submitLabel="Resolve" variant="outlined"
        fields={[{ name: "resolution", label: "Resolution", required: true, multiline: true }]}
        onSubmit={(v) => act.mutateAsync({ action: "resolve_query", body: { ...v, query_id: id, pack_changed: changed } })}>
        <FormControlLabel control={<Switch checked={changed} onChange={(e) => setChanged(e.target.checked)} />}
          label="The response changed the pack (creates a new pack version)" />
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
        <Section title="Post-approval handoffs" sub="Start only after Credit's approval; approved terms pass unchanged (BR-P06, BR-P07)">
          {(st.handoffs ?? []).length === 0 ? <Empty>Handoffs start once approval is recorded and post-approval has run.</Empty> : (
            <Table size="small"><TableHead><TableRow><TableCell>Task</TableCell><TableCell>Status</TableCell><TableCell>Owner</TableCell><TableCell /></TableRow></TableHead>
              <TableBody>{st.handoffs.map((h: any, i: number) => (
                <TableRow key={i}><TableCell>{h.task}</TableCell>
                  <TableCell><Chip size="small" color={["complete", "closed"].includes(h.status) ? "success" : "default"} label={h.status} />{h.reason && <Typography variant="caption"> {h.reason}</Typography>}</TableCell>
                  <TableCell><Typography variant="caption">{h.owner}</Typography></TableCell>
                  <TableCell align="right">{p.update_handoff?.allowed && !["complete", "closed"].includes(h.status) && (
                    <ActionDialog button="Update" title={`Handoff: ${h.task}`} submitLabel="Update" variant="text"
                      fields={[{ name: "status", label: "Status", options: ["in progress", "complete", "closed"] }, { name: "reason", label: "Reason (required if closed)" }]}
                      onSubmit={(v) => act.mutateAsync({ action: "update_handoff", body: { ...v, kind: "handoff", idx: i } })} />)}</TableCell></TableRow>))}</TableBody></Table>)}
        </Section>
      </Grid>
      <Grid size={{ xs: 12, md: 5 }}>
        <Section title="Conditions of approval" sub="Satisfied with evidence before dependent steps (BR-P08)">
          {(st.conditions_status ?? []).length === 0 ? <Empty>None.</Empty> : (
            <Stack spacing={1}>{st.conditions_status.map((c: any, i: number) => (
              <Stack key={i} direction="row" spacing={1} alignItems="center" justifyContent="space-between">
                <Typography variant="body2">{c.condition}{c.evidence && <Typography component="span" variant="caption"> — evidence {c.evidence}</Typography>}</Typography>
                {c.status === "satisfied" ? <Chip size="small" color="success" label="satisfied" />
                  : p.update_handoff?.allowed ? (
                    <ActionDialog button="Mark satisfied" title={`Condition: ${c.condition}`} submitLabel="Mark satisfied" variant="outlined"
                      fields={[{ name: "evidence", label: "Evidence", required: true }]}
                      onSubmit={(v) => act.mutateAsync({ action: "update_handoff", body: { ...v, kind: "condition", idx: i } })} />)
                    : <Chip size="small" label="open" />}
              </Stack>))}</Stack>)}
          {st.next_review && <Alert severity="info" sx={{ mt: 2 }}>Next review due <b>{st.next_review.due}</b> ({st.next_review.cadence_months}-month cadence)</Alert>}
        </Section>
      </Grid>
    </Grid>
  );
}

// ---------------------------------------------------------------- Audit
export { default as AuditTab } from "./AuditTab";

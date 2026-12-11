import { useRef, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Button, Dialog, DialogActions, DialogContent, DialogTitle, MenuItem, Stack, TextField, Typography } from "@mui/material";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import { api, type Perm } from "../api";
import { useNotify } from "../notify";
import { Locked } from "./bits";

/** A select option: a plain string, or a value sent to the server with a different label shown. */
export type Option = string | { value: string; label: string };
/** `date` shows a date picker (sent as YYYY-MM-DD); `document` picks a case document or uploads a new one. */
export type Field = {
  name: string; label: string; required?: boolean; multiline?: boolean; options?: Option[]; initial?: string;
  type?: "text" | "date" | "document";
};
const optValue = (o: Option) => (typeof o === "string" ? o : o.value);
const optLabel = (o: Option) => (typeof o === "string" ? o : o.label);
export const today = () => new Date().toISOString().slice(0, 10);

/** A button that opens a dialog collecting the fields an action needs, with the evidence the
 *  approver must see (`children`) shown above the form. With `perm` and no permission, the button
 *  stays visible but locked, and says who can act. `sid` lets a document field upload a file. */
export default function ActionDialog({ button, title, fields = [], children, submitLabel = "Confirm", onSubmit,
  variant = "contained", disabled, color = "primary", perm, sid }: {
  button: ReactNode; title: string; fields?: Field[]; children?: ReactNode; submitLabel?: string; disabled?: boolean;
  onSubmit: (values: Record<string, string>) => Promise<unknown>; variant?: "contained" | "outlined" | "text";
  color?: "primary" | "error" | "warning" | "success"; perm?: Perm; sid?: string;
}) {
  const init = () => Object.fromEntries(fields.map((f) => [f.name, f.initial ?? (f.options?.length ? optValue(f.options[0]) : "")]));
  const [open, setOpen] = useState(false);
  const [values, setValues] = useState<Record<string, string>>(init);
  const [uploaded, setUploaded] = useState<Option[]>([]);
  const [busy, setBusy] = useState(false);
  if (perm && !perm.allowed) return <Locked button={button} perm={perm} />;
  const missing = fields.some((f) => f.required && !values[f.name]?.trim());
  const submit = async () => {
    setBusy(true);
    try { await onSubmit(values); setOpen(false); } catch { /* reported by the caller's notifier */ } finally { setBusy(false); }
  };
  return (
    <>
      <Button size="small" variant={variant} color={color} disabled={disabled}
        onClick={() => { setValues(init()); setUploaded([]); setOpen(true); }}>{button}</Button>
      <Dialog open={open} onClose={() => !busy && setOpen(false)} fullWidth maxWidth="sm">
        <DialogTitle>{title}</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            {children}
            {fields.map((f) => f.type === "document" ? (
              <DocumentField key={f.name} field={f} sid={sid} value={values[f.name] ?? ""} extra={uploaded}
                onChange={(v) => setValues((cur) => ({ ...cur, [f.name]: v }))}
                onUploaded={(o) => setUploaded((cur) => [o, ...cur])} />
            ) : (
              <TextField key={f.name} label={f.label} required={f.required} multiline={f.multiline} minRows={f.multiline ? 4 : undefined}
                type={f.type === "date" ? "date" : undefined} slotProps={f.type === "date" ? { inputLabel: { shrink: true } } : undefined}
                select={!!f.options} value={values[f.name] ?? ""} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}>
                {f.options?.map((o) => <MenuItem key={optValue(o)} value={optValue(o)}>{optLabel(o)}</MenuItem>)}
              </TextField>
            ))}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setOpen(false)} disabled={busy}>Cancel</Button>
          <Button variant="contained" color={color} onClick={submit} disabled={busy || missing}>{submitLabel}</Button>
        </DialogActions>
      </Dialog>
    </>
  );
}

/** Pick one of the case's documents, or upload a new one without leaving the dialog. */
function DocumentField({ field, sid, value, extra, onChange, onUploaded }: {
  field: Field; sid?: string; value: string; extra: Option[];
  onChange: (v: string) => void; onUploaded: (o: Option) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const qc = useQueryClient();
  const { fail } = useNotify();
  const [busy, setBusy] = useState(false);
  const options = [...extra, ...(field.options ?? []).filter((o) => !extra.some((e) => optValue(e) === optValue(o)))];
  const upload = async (files: FileList | null) => {
    if (!sid || !files?.length) return;
    const form = new FormData();
    form.append("files", files[0]);
    setBusy(true);
    try {
      const r = await api.upload(sid, form);
      const d = r.documents[0];
      if (d) { onUploaded({ value: d.doc_id, label: `${d.filename} (just uploaded)` }); onChange(d.doc_id); }
      qc.invalidateQueries({ queryKey: ["case", sid] });
    } catch (e) { fail(e); } finally { setBusy(false); if (input.current) input.current.value = ""; }
  };
  return (
    <Stack spacing={0.75}>
      {options.length > 0 ? (
        <TextField select label={field.label} required={field.required} value={value} onChange={(e) => onChange(e.target.value)}>
          {options.map((o) => <MenuItem key={optValue(o)} value={optValue(o)}>{optLabel(o)}</MenuItem>)}
        </TextField>
      ) : <Typography variant="body2" color="text.secondary">
        {field.label}: no documents on this case yet. {sid ? "Upload one below." : "Ask the case owner to upload it."}</Typography>}
      {sid && (
        <Stack direction="row" spacing={1} alignItems="center">
          <Button size="small" variant="text" startIcon={<UploadFileIcon />} disabled={busy} onClick={() => input.current?.click()}>
            {busy ? "Uploading…" : "Upload a new file"}
          </Button>
          <input ref={input} type="file" hidden accept=".pdf,.docx,.xlsx,.csv,.txt,.eml,.png,.jpg,.jpeg,.tif,.tiff,.html,.htm,.xhtml"
            onChange={(e) => upload(e.target.files)} />
        </Stack>
      )}
    </Stack>
  );
}

/** The case's documents as select options, newest first. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const docOptions = (docs: any[] | undefined): Option[] =>
  [...(docs ?? [])].reverse().map((x) => ({ value: x.doc_id, label: `${x.filename} (${String(x.uploaded_at).slice(0, 10)})` }));

import { useState } from "react";
import {
  Alert, Box, Button, Chip, Dialog, DialogActions, DialogContent, DialogTitle,
  FormControlLabel, Link, MenuItem, Radio, RadioGroup, Stack, TextField, Typography,
} from "@mui/material";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import type { Party, RegistryCandidate } from "../api";
import { isSafeHttpUrl } from "./EvidenceSources";

export default function DiscrepancyDialog({
  discrepancy,
  party,
  verificationUrl,
  providerName,
  onSubmit,
}: {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  discrepancy: Record<string, any>;
  party?: Party;
  verificationUrl?: string | null;
  providerName?: string | null;
  onSubmit: (payload: Record<string, unknown>) => Promise<unknown>;
}) {
  const candidates: RegistryCandidate[] = Array.isArray(discrepancy.candidate_records)
    ? discrepancy.candidate_records
    : [];
  const isPartyDiscrepancy = Boolean(discrepancy.party_id && party);
  const isOmittedRegistryPerson = !isPartyDiscrepancy && Boolean(discrepancy.registry_party_id);
  const defaultMode = isPartyDiscrepancy
    ? (candidates.length > 0 ? "adopt_ch" : "manual_evidence")
    : "acknowledge";

  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState<string>(defaultMode);
  const [candidateIdx, setCandidateIdx] = useState<number>(0);
  const [officialName, setOfficialName] = useState<string>(party?.name ?? "");
  const [dob, setDob] = useState<string>(party?.dob ?? "");
  const [nationality, setNationality] = useState<string>(party?.nationality ?? "");
  const [evidenceRef, setEvidenceRef] = useState<string>("");
  const [resolution, setResolution] = useState<string>("");

  const resetAndOpen = () => {
    setMode(defaultMode);
    setCandidateIdx(0);
    setOfficialName(party?.name ?? "");
    setDob(party?.dob ?? "");
    setNationality(party?.nationality ?? "");
    setEvidenceRef("");
    setResolution("");
    setOpen(true);
  };

  const missingRequired =
    !resolution.trim() ||
    (isPartyDiscrepancy && mode === "adopt_ch" && candidates.length === 0) ||
    (isPartyDiscrepancy && mode === "manual_evidence" && (!officialName.trim() || !evidenceRef.trim()));

  const handleConfirm = async () => {
    setBusy(true);
    try {
      const payload: Record<string, unknown> = { resolution: resolution.trim() };
      if (isPartyDiscrepancy) {
        payload.mode = mode;
        if (mode === "adopt_ch") {
          payload.candidate_idx = candidateIdx;
        } else if (mode === "manual_evidence") {
          payload.official_name = officialName.trim();
          payload.evidence_ref = evidenceRef.trim();
          if (dob.trim()) payload.dob = dob.trim();
          if (nationality.trim()) payload.nationality = nationality.trim();
        }
      } else if (isOmittedRegistryPerson && mode === "dismiss") {
        payload.mode = "dismiss";
      }
      await onSubmit(payload);
      setOpen(false);
    } catch {
      /* error surfaced by caller's notifier */
    } finally {
      setBusy(false);
    }
  };

  const selectedCand = candidates[candidateIdx];

  return (
    <>
      <Button size="small" variant="outlined" onClick={resetAndOpen}>
        Resolve
      </Button>
      <Dialog open={open} onClose={() => !busy && setOpen(false)} fullWidth maxWidth="sm">
        <DialogTitle>
          Resolve registry discrepancy{discrepancy.party_id ? ` — ${discrepancy.party_id}` : ""}
        </DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Alert severity="info">
              <b>{discrepancy.field}</b>: supplied “{discrepancy.supplied ?? "—"}”, registry “{discrepancy.registry ?? "—"}” ({discrepancy.issue})
              {isSafeHttpUrl(verificationUrl) && (
                <Box sx={{ mt: 0.5 }}>
                  <Link
                    href={verificationUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    underline="hover"
                    variant="caption"
                    sx={{ display: "inline-flex", alignItems: "center", gap: 0.4 }}
                  >
                    Verify on {providerName ?? "Companies House"} <OpenInNewIcon sx={{ fontSize: 12 }} />
                  </Link>
                </Box>
              )}
            </Alert>

            {isPartyDiscrepancy && (
              <>
                <TextField
                  select
                  label="Resolution mode (Onboarding Analyst only)"
                  value={mode}
                  onChange={(e) => setMode(e.target.value)}
                >
                  <MenuItem value="adopt_ch" disabled={candidates.length === 0}>
                    Mode A — Adopt official Companies House record (read-only, auto-screens)
                  </MenuItem>
                  <MenuItem value="manual_evidence">
                    Mode B — Manual identity entry with documentary evidence (not on Companies House)
                  </MenuItem>
                  <MenuItem value="dismiss">
                    Mode C — Dismiss as not an active party (listed in error / resigned)
                  </MenuItem>
                </TextField>

                {mode === "adopt_ch" && candidates.length > 0 && (
                  <Box sx={{ border: 1, borderColor: "divider", borderRadius: 1.5, p: 1.5 }}>
                    <Typography variant="caption" fontWeight={600} display="block" sx={{ mb: 1 }}>
                      Official Companies House record (copied read-only — dealer spelling kept as alias)
                    </Typography>
                    {candidates.length > 1 ? (
                      <RadioGroup
                        value={String(candidateIdx)}
                        onChange={(e) => setCandidateIdx(Number(e.target.value))}
                      >
                        {candidates.map((c, idx) => (
                          <FormControlLabel
                            key={idx}
                            value={String(idx)}
                            control={<Radio size="small" />}
                            label={
                              <Typography variant="body2">
                                <b>{c.name}</b>
                                {c.dob ? ` · born ${c.dob}` : ""}
                                {c.nationality ? ` · ${c.nationality}` : ""}
                                {c.officer_id ? ` · ID ${c.officer_id}` : ""}
                              </Typography>
                            }
                          />
                        ))}
                      </RadioGroup>
                    ) : (
                      selectedCand && (
                        <Stack direction="row" spacing={0.75} alignItems="center" flexWrap="wrap" useFlexGap>
                          <Typography variant="body2" fontWeight={600}>{selectedCand.name}</Typography>
                          {selectedCand.dob && <Chip size="small" label={`DOB ${selectedCand.dob}`} variant="outlined" />}
                          {selectedCand.nationality && <Chip size="small" label={selectedCand.nationality} variant="outlined" />}
                          {selectedCand.officer_id && <Chip size="small" label={`ID ${selectedCand.officer_id}`} variant="outlined" />}
                        </Stack>
                      )
                    )}
                    <Typography variant="caption" color="text.secondary" display="block" sx={{ mt: 1 }}>
                      Saving will immediately run UK Sanctions and Adverse Media checks on this official identity.
                    </Typography>
                  </Box>
                )}

                {mode === "manual_evidence" && (
                  <Stack spacing={1.5} sx={{ border: 1, borderColor: "divider", borderRadius: 1.5, p: 1.5 }}>
                    <Typography variant="caption" color="text.secondary">
                      Fallback only when the individual is not listed on Companies House (e.g. &lt;25% shareholder) or the registry is unavailable. Documentary ID evidence is mandatory.
                    </Typography>
                    <TextField
                      label="Official full legal name"
                      required
                      size="small"
                      value={officialName}
                      onChange={(e) => setOfficialName(e.target.value)}
                    />
                    <Stack direction={{ xs: "column", sm: "row" }} spacing={1.5}>
                      <TextField
                        label="Date of birth (YYYY-MM or YYYY-MM-DD)"
                        size="small"
                        fullWidth
                        value={dob}
                        onChange={(e) => setDob(e.target.value)}
                      />
                      <TextField
                        label="Nationality"
                        size="small"
                        fullWidth
                        value={nationality}
                        onChange={(e) => setNationality(e.target.value)}
                      />
                    </Stack>
                    <TextField
                      label="Documentary evidence reference (e.g. Passport scan / uploaded ID doc)"
                      required
                      size="small"
                      value={evidenceRef}
                      onChange={(e) => setEvidenceRef(e.target.value)}
                    />
                  </Stack>
                )}

                {mode === "dismiss" && (
                  <Alert severity="warning">
                    This party ({party?.name}, {discrepancy.party_id}) will be marked dismissed and excluded from mandatory screening checks.
                  </Alert>
                )}
              </>
            )}

            {isOmittedRegistryPerson && (
              <TextField
                select
                label="Action on Companies House person omitted by dealer"
                value={mode}
                onChange={(e) => setMode(e.target.value)}
              >
                <MenuItem value="acknowledge">
                  Keep active in check register ({discrepancy.registry_party_id} added from Companies House)
                </MenuItem>
                <MenuItem value="dismiss">
                  Dismiss {discrepancy.registry_party_id} (resigned / filing lag — exclude from checks)
                </MenuItem>
              </TextField>
            )}

            <TextField
              label="Resolution rationale"
              required
              multiline
              minRows={3}
              value={resolution}
              onChange={(e) => setResolution(e.target.value)}
            />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setOpen(false)} disabled={busy}>
            Cancel
          </Button>
          <Button variant="contained" onClick={handleConfirm} disabled={busy || missingRequired}>
            {isPartyDiscrepancy && mode !== "dismiss" ? "Resolve & run screening" : "Resolve"}
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}

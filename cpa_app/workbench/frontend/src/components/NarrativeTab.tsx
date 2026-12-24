import { useState, type ReactNode } from "react";
import {
  Accordion,
  AccordionDetails,
  AccordionSummary,
  Alert,
  Box,
  Button,
  Grid2 as Grid,
  LinearProgress,
  Link,
  Stack,
  TextField,
  Typography,
  type SxProps,
  type Theme,
} from "@mui/material";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ExpandMoreIcon from "@mui/icons-material/ExpandMore";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import WarningAmberIcon from "@mui/icons-material/WarningAmber";
import { docUrl, label, type CaseDetail } from "../api";
import { useAct } from "../hooks";
import { plain } from "../words";
import ActionDialog from "./ActionDialog";
import { Locked } from "./bits";
import {
  OptionACard,
  OptionACardFooter,
  OptionACardHeader,
  OptionAInsetTray,
  OptionAPill,
  optionAOutlinedButtonSx,
  optionAPrimaryButtonSx,
  useOptionAPalette,
  type OptionAPalette,
} from "./SectionCard";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;
type SxObject = Exclude<SxProps<Theme>, ReadonlyArray<unknown> | ((theme: Theme) => unknown)>;

type NarrativeTabProps = { d: CaseDetail };

/** Visual-only formatting for a single prose paragraph; renders every word verbatim. */
function renderParagraph(text: string, p: OptionAPalette): ReactNode {
  const match = text.match(/^([^\r\n:]{1,40}:)(\s+[\s\S]*)$/);
  if (match) {
    const lead = match[1];
    const rest = match[2];
    const looksLikeUrl = /https?|ftp|mailto|www\./i.test(lead) || rest.startsWith("//");
    if (!looksLikeUrl) {
      return (
        <>
          <Box component="span" sx={{ fontWeight: 700, color: p.ink }}>
            {lead}
          </Box>
          {rest}
        </>
      );
    }
  }
  return text;
}

/** Single evidence entry wrapped as a crisp mini-card, linked when it references a case document. */
function EvidenceCard({
  d,
  text,
  p,
}: {
  d: CaseDetail;
  text: string;
  p: OptionAPalette;
}) {
  const doc = (d.state.documents ?? []).find(
    (x: Any) => (x.doc_id && text.includes(x.doc_id)) || (x.filename && text.includes(x.filename)),
  );
  const shown = doc ? text.replace(doc.doc_id, doc.filename) : text;

  return (
    <Box
      sx={{
        px: 1.35,
        py: 1,
        borderRadius: "8px",
        bgcolor: p.tileBg,
        border: "1px solid",
        borderColor: p.tileBorder,
        fontSize: 12.5,
        lineHeight: 1.45,
        wordBreak: "break-word",
      }}
    >
      {doc ? (
        <Link
          href={docUrl(d.sid, doc.doc_id)}
          target="_blank"
          rel="noopener noreferrer"
          underline="hover"
          sx={{
            display: "inline-flex",
            alignItems: "flex-start",
            gap: 0.55,
            fontSize: 12.5,
            fontWeight: 600,
            lineHeight: 1.45,
            color: p.emeraldText,
            wordBreak: "break-word",
          }}
        >
          <span>{shown}</span>
          <OpenInNewIcon sx={{ fontSize: 13.5, mt: "2px", flexShrink: 0 }} />
        </Link>
      ) : (
        <Typography component="span" sx={{ fontSize: 12.5, lineHeight: 1.45, color: p.inkProse, wordBreak: "break-word" }}>
          {text}
        </Typography>
      )}
    </Box>
  );
}

/** Renders the narrative review workflow with Option A light/dark styling. */
export function NarrativeTab({ d }: NarrativeTabProps) {
  const p = useOptionAPalette();
  const st = d.state;
  const act = useAct(d.sid);
  const perms = d.permissions;
  const [editing, setEditing] = useState<Record<string, string | undefined>>({});

  const sections = Object.entries(st.sections ?? {}) as [string, Any][];

  if (!sections.length) {
    return (
      <OptionACard>
        <OptionACardHeader
          title="Narrative Review"
          subtitle="Review each drafted section against its cited evidence before submitting to Credit."
        />
        <Box sx={{ px: { xs: 2, sm: 2.5 }, py: 2.5 }}>
          <OptionAInsetTray sx={{ p: 2.25 }}>
            <Typography variant="body2" sx={{ color: p.inkSub }}>
              No narrative sections have been drafted yet.
            </Typography>
          </OptionAInsetTray>
        </Box>
      </OptionACard>
    );
  }

  const acceptedCount = sections.filter(([, s]) => Boolean(s.reviewed)).length;
  const allAccepted = acceptedCount === sections.length;
  const progressPct = (100 * acceptedCount) / sections.length;

  const review = (name: string, decision: string, extra: Record<string, string> = {}) =>
    act
      .mutateAsync({
        action: "review_section",
        body: { section: name, decision, ...extra, _prereq: d.prereq[`sec:${name}`] },
      })
      .then(() => setEditing((cur) => ({ ...cur, [name]: undefined })));

  const jumpToSection = (name: string) => {
    const el = document.getElementById(`narrative-section-${name}`);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <Stack spacing={2.25}>
      {/* Top summary & quick-jump strip */}
      <OptionACard>
        <Box sx={{ px: { xs: 2, sm: 2.5 }, py: 2 }}>
          <Stack
            direction={{ xs: "column", sm: "row" }}
            spacing={1.5}
            justifyContent="space-between"
            alignItems={{ sm: "center" }}
          >
            <Box sx={{ minWidth: 0 }}>
              <Typography
                variant="h6"
                sx={{ fontSize: 16.5, fontWeight: 700, letterSpacing: "-0.015em", color: p.ink }}
              >
                Narrative Review
              </Typography>
              <Typography variant="body2" sx={{ mt: 0.3, fontSize: 13, color: p.inkSub }}>
                Review each drafted section against its cited evidence before submitting to Credit.
              </Typography>
            </Box>
            <OptionAPill
              tone={allAccepted ? "emerald" : "amber"}
              icon={allAccepted ? <CheckCircleIcon sx={{ fontSize: 14 }} /> : undefined}
              sx={{ flexShrink: 0, alignSelf: { xs: "flex-start", sm: "center" } }}
            >
              {acceptedCount} of {sections.length} accepted
            </OptionAPill>
          </Stack>

          <LinearProgress
            variant="determinate"
            value={progressPct}
            sx={{
              mt: 1.75,
              height: 4,
              borderRadius: "999px",
              bgcolor: p.dark ? "rgba(255,255,255,0.08)" : "#ECE9E1",
              "& .MuiLinearProgress-bar": {
                borderRadius: "999px",
                bgcolor: allAccepted ? p.emerald : p.amberAccent,
              },
            }}
          />

          <Stack direction="row" spacing={0.85} flexWrap="wrap" useFlexGap sx={{ mt: 1.75 }}>
            {sections.map(([name, s]) => {
              const sectionFindings = (st.critic_findings ?? []).filter((f: Any) => f.section === name);
              const accepted = Boolean(s.reviewed);
              const hasFindings = !accepted && sectionFindings.length > 0;
              return (
                <Box
                  key={name}
                  component="button"
                  type="button"
                  onClick={() => jumpToSection(name)}
                  sx={{
                    appearance: "none",
                    cursor: "pointer",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 0.7,
                    px: 1.3,
                    py: 0.55,
                    borderRadius: "999px",
                    border: "1px solid",
                    borderColor: accepted
                      ? p.emeraldBorder
                      : hasFindings
                        ? p.amberBorder
                        : p.pillBorder,
                    bgcolor: accepted
                      ? p.emeraldBg
                      : hasFindings
                        ? p.amberBg
                        : p.pillBg,
                    color: accepted
                      ? p.emeraldText
                      : hasFindings
                        ? p.amberText
                        : p.pillText,
                    fontFamily: "inherit",
                    fontSize: 12.5,
                    fontWeight: 600,
                    lineHeight: 1.3,
                    transition: "background-color 140ms ease, border-color 140ms ease",
                    "&:hover": {
                      borderColor: accepted
                        ? p.emerald
                        : p.amberAccent,
                      bgcolor: p.dark ? "rgba(255,255,255,0.08)" : p.btnHoverBg,
                    },
                    "&:focus-visible": {
                      outline: `2px solid ${p.emerald}`,
                      outlineOffset: 2,
                    },
                  }}
                >
                  {accepted ? (
                    <CheckCircleIcon sx={{ fontSize: 14, color: p.emeraldText, flexShrink: 0 }} />
                  ) : hasFindings ? (
                    <WarningAmberIcon sx={{ fontSize: 14, color: p.amberText, flexShrink: 0 }} />
                  ) : (
                    <Box
                      component="span"
                      sx={{
                        width: 6.5,
                        height: 6.5,
                        borderRadius: "50%",
                        bgcolor: p.amberAccent,
                        flexShrink: 0,
                      }}
                    />
                  )}
                  <span>{label(name)}</span>
                </Box>
              );
            })}
          </Stack>
        </Box>
      </OptionACard>

      {/* Section cards */}
      {sections.map(([name, s]) => {
        const findings = (st.critic_findings ?? []).filter((f: Any) => f.section === name);
        const evidence: string[] = s.evidence ?? [];
        const ed = editing[name];
        const isEditing = ed !== undefined;
        const accepted = Boolean(s.reviewed);
        const diff = d.diffs?.[name];

        const rawParagraphs = String(s.text ?? "")
          .split(/\r?\n\s*\r?\n/)
          .map((para) => para.trim())
          .filter(Boolean);
        const hasDraftBanner = rawParagraphs.length > 0 && /^DRAFT\b/i.test(rawParagraphs[0]);
        const draftNotice = hasDraftBanner ? plain(rawParagraphs[0]) : null;
        const bodyParagraphs = hasDraftBanner ? rawParagraphs.slice(1) : rawParagraphs;

        return (
          <OptionACard
            key={name}
            id={`narrative-section-${name}`}
            accentStripe={accepted ? "emerald" : "amber"}
            sx={{ scrollMarginTop: 88 }}
          >
            <OptionACardHeader
              title={label(name)}
              badge={
                <Stack direction="row" spacing={0.75} alignItems="center" flexWrap="wrap" useFlexGap>
                  <OptionAPill tone="stone" mono>
                    v{s.version}
                  </OptionAPill>
                  {findings.length > 0 && (
                    <OptionAPill
                      tone="amber"
                      icon={<WarningAmberIcon sx={{ fontSize: 13.5 }} />}
                    >
                      {findings.length} reviewer note{findings.length === 1 ? "" : "s"}
                    </OptionAPill>
                  )}
                </Stack>
              }
              action={
                accepted ? (
                  <OptionAPill
                    tone="emerald"
                    icon={<CheckCircleIcon sx={{ fontSize: 14 }} />}
                  >
                    Accepted by {s.reviewed_by || "Case Owner"}
                  </OptionAPill>
                ) : (
                  <OptionAPill
                    tone="amber"
                    icon={
                      <Box
                        component="span"
                        sx={{
                          width: 6.5,
                          height: 6.5,
                          borderRadius: "50%",
                          bgcolor: p.amberAccent,
                        }}
                      />
                    }
                  >
                    Draft · Needs review
                  </OptionAPill>
                )
              }
            />

            <Box sx={{ px: { xs: 2, sm: 2.5 }, py: 2.25 }}>
              <Stack spacing={2}>
                {/* Full-width reviewer findings */}
                {findings.length > 0 && (
                  <Stack spacing={1}>
                    {findings.map((f: Any, i: number) => {
                      const issueText = plain(f.issue).replace(/\.$/, "");
                      const changeText = plain(f.required_change);
                      return (
                        <Alert
                          key={i}
                          severity="warning"
                          icon={<WarningAmberIcon sx={{ fontSize: 19, color: p.amberText }} />}
                          sx={{
                            borderRadius: "9px",
                            bgcolor: p.amberBg,
                            border: "1px solid",
                            borderColor: p.amberBorder,
                            color: p.ink,
                            fontSize: 13.25,
                            lineHeight: 1.5,
                            py: 0.75,
                            px: 1.6,
                            "& .MuiAlert-icon": { py: 0.65, mr: 1.1 },
                            "& .MuiAlert-message": { py: 0.5 },
                          }}
                        >
                          <Box component="span" sx={{ fontWeight: 700, color: p.amberText }}>
                            Reviewer finding:
                          </Box>{" "}
                          {issueText}
                          {changeText ? `. ${changeText}` : issueText ? "." : ""}
                        </Alert>
                      );
                    })}
                  </Stack>
                )}

                {/* Two-column body: prose | evidence rail */}
                <Grid container spacing={2.5} alignItems="flex-start">
                  <Grid size={{ xs: 12, md: 7, lg: 8 }}>
                    {isEditing ? (
                      <TextField
                        multiline
                        minRows={8}
                        fullWidth
                        value={ed}
                        onChange={(e) => setEditing((cur) => ({ ...cur, [name]: e.target.value }))}
                        aria-label={`Edit ${label(name)}`}
                        sx={{
                          "& .MuiOutlinedInput-root": {
                            borderRadius: "10px",
                            bgcolor: p.trayBg,
                            color: p.inkProse,
                            fontSize: 14.5,
                            lineHeight: 1.68,
                            "& fieldset": { borderColor: p.cardBorder },
                            "&:hover fieldset": {
                              borderColor: p.dark ? "rgba(255,255,255,0.22)" : "#B5B0A4",
                            },
                            "&.Mui-focused fieldset": {
                              borderColor: p.emerald,
                              borderWidth: "1.5px",
                            },
                          },
                        }}
                      />
                    ) : (
                      <Stack spacing={1.6}>
                        {draftNotice && (
                          <Box
                            sx={{
                              px: 1.5,
                              py: 1,
                              borderRadius: "8px",
                              bgcolor: p.trayBg,
                              border: "1px solid",
                              borderColor: p.trayBorder,
                              borderLeftWidth: 3,
                              borderLeftColor: accepted ? p.emerald : p.amberAccent,
                            }}
                          >
                            <Typography
                              sx={{
                                fontSize: 12.5,
                                fontWeight: 500,
                                lineHeight: 1.5,
                                color: p.inkSub,
                              }}
                            >
                              {draftNotice}
                            </Typography>
                          </Box>
                        )}
                        {bodyParagraphs.length > 0 ? (
                          <Stack spacing={1.65}>
                            {bodyParagraphs.map((para, idx) => (
                              <Typography
                                key={idx}
                                sx={{
                                  fontSize: 14.5,
                                  lineHeight: 1.72,
                                  color: p.inkProse,
                                  whiteSpace: "pre-wrap",
                                  wordBreak: "break-word",
                                }}
                              >
                                {renderParagraph(para, p)}
                              </Typography>
                            ))}
                          </Stack>
                        ) : !draftNotice ? (
                          <Typography sx={{ fontSize: 14, fontStyle: "italic", color: p.inkMuted }}>
                            No text recorded for this section.
                          </Typography>
                        ) : null}
                      </Stack>
                    )}
                  </Grid>

                  <Grid size={{ xs: 12, md: 5, lg: 4 }}>
                    <OptionAInsetTray sx={{ p: 1.75 }}>
                      <Stack
                        direction="row"
                        spacing={1}
                        justifyContent="space-between"
                        alignItems="center"
                        sx={{ mb: 1.25 }}
                      >
                        <Typography
                          sx={{
                            fontSize: 11,
                            fontWeight: 700,
                            letterSpacing: "0.06em",
                            textTransform: "uppercase",
                            color: p.inkMuted,
                          }}
                        >
                          Evidence relied on
                        </Typography>
                        <OptionAPill tone="stone" mono sx={{ fontSize: 11, px: 0.85, py: 0.1 }}>
                          {evidence.length}
                        </OptionAPill>
                      </Stack>

                      {evidence.length > 0 ? (
                        <Box
                          sx={{
                            maxHeight: 340,
                            overflowY: "auto",
                            pr: 0.5,
                            scrollbarWidth: "thin",
                            scrollbarColor: p.dark
                              ? "rgba(255,255,255,0.18) transparent"
                              : "rgba(24,26,23,0.18) transparent",
                            "&::-webkit-scrollbar": { width: 6 },
                            "&::-webkit-scrollbar-track": { bgcolor: "transparent" },
                            "&::-webkit-scrollbar-thumb": {
                              borderRadius: "999px",
                              bgcolor: p.dark ? "rgba(255,255,255,0.18)" : "rgba(24,26,23,0.18)",
                            },
                            "&::-webkit-scrollbar-thumb:hover": {
                              bgcolor: p.dark ? "rgba(255,255,255,0.28)" : "rgba(24,26,23,0.3)",
                            },
                          }}
                        >
                          <Stack spacing={0.85}>
                            {evidence.map((item, idx) => (
                              <EvidenceCard key={`${item}-${idx}`} d={d} text={item} p={p} />
                            ))}
                          </Stack>
                        </Box>
                      ) : (
                        <Box
                          sx={{
                            px: 1.35,
                            py: 1.1,
                            borderRadius: "8px",
                            bgcolor: p.errorBg,
                            border: "1px solid",
                            borderColor: p.errorBorder,
                          }}
                        >
                          <Typography sx={{ fontSize: 12.5, lineHeight: 1.45, color: p.errorText }}>
                            No evidence cited yet — every statement must be supported by a source.
                          </Typography>
                        </Box>
                      )}

                      {diff && (
                        <Accordion
                          disableGutters
                          elevation={0}
                          sx={{
                            mt: 1.5,
                            bgcolor: p.tileBg,
                            border: "1px solid",
                            borderColor: p.tileBorder,
                            borderRadius: "8px !important",
                            backgroundImage: "none",
                            overflow: "hidden",
                            "&::before": { display: "none" },
                          }}
                        >
                          <AccordionSummary
                            expandIcon={<ExpandMoreIcon sx={{ fontSize: 18, color: p.inkSub }} />}
                            sx={{
                              minHeight: 40,
                              px: 1.35,
                              "& .MuiAccordionSummary-content": { my: 0.75 },
                            }}
                          >
                            <Typography sx={{ fontSize: 12.5, fontWeight: 600, color: p.ink }}>
                              Changes from previous version
                            </Typography>
                          </AccordionSummary>
                          <AccordionDetails
                            sx={{
                              px: 1.35,
                              pt: 0,
                              pb: 1.25,
                              borderTop: "1px solid",
                              borderColor: p.divider,
                            }}
                          >
                            <Box
                              component="pre"
                              sx={{
                                mt: 1,
                                mb: 0,
                                p: 1.1,
                                borderRadius: "6px",
                                bgcolor: p.trayBg,
                                border: "1px solid",
                                borderColor: p.trayBorder,
                                color: p.inkProse,
                                fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
                                fontSize: 11.5,
                                lineHeight: 1.5,
                                overflowX: "auto",
                              }}
                            >
                              {diff}
                            </Box>
                          </AccordionDetails>
                        </Accordion>
                      )}
                    </OptionAInsetTray>
                  </Grid>
                </Grid>
              </Stack>
            </Box>

            {!accepted && (
              <OptionACardFooter
                left={
                  <Typography variant="body2" sx={{ fontSize: 12.75, color: p.inkSub }}>
                    {perms.review_section?.allowed
                      ? isEditing
                        ? "Editing section text — save to apply your amendment."
                        : "Review the narrative and cited evidence, then record your decision."
                      : "Only authorised reviewers can record a decision."}
                  </Typography>
                }
                right={
                  perms.review_section?.allowed ? (
                    isEditing ? (
                      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                        <Button
                          size="small"
                          variant="outlined"
                          onClick={() => setEditing((cur) => ({ ...cur, [name]: undefined }))}
                          sx={optionAOutlinedButtonSx(p, "neutral")}
                        >
                          Cancel
                        </Button>
                        <Button
                          size="small"
                          variant="contained"
                          disabled={act.isPending || !ed.trim()}
                          onClick={() => review(name, "amend", { text: ed })}
                          sx={optionAPrimaryButtonSx(p)}
                        >
                          Save amended text
                        </Button>
                      </Stack>
                    ) : (
                      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap" useFlexGap>
                        <Box sx={{ "& .MuiButton-outlined": optionAOutlinedButtonSx(p, "error") as SxObject }}>
                          <ActionDialog
                            button="Reject"
                            title={`Reject ${label(name)}`}
                            submitLabel="Reject section"
                            variant="outlined"
                            color="error"
                            fields={[
                              {
                                name: "reason",
                                label: "Why it is rejected, so it can be redrafted",
                                required: true,
                                multiline: true,
                              },
                            ]}
                            onSubmit={(v) => review(name, "reject", { reason: v.reason })}
                          >
                            <Typography variant="body2" color="text.secondary">
                              The section is removed from the pack and has to be drafted again.
                            </Typography>
                          </ActionDialog>
                        </Box>
                        <Button
                          size="small"
                          variant="outlined"
                          onClick={() => setEditing((cur) => ({ ...cur, [name]: s.text }))}
                          sx={optionAOutlinedButtonSx(p, "neutral")}
                        >
                          Amend
                        </Button>
                        <Button
                          size="small"
                          variant="contained"
                          disabled={act.isPending}
                          onClick={() => review(name, "accept")}
                          sx={optionAPrimaryButtonSx(p)}
                        >
                          Accept
                        </Button>
                      </Stack>
                    )
                  ) : (
                    <Box sx={{ "& .MuiButton-outlined": optionAOutlinedButtonSx(p, "neutral") as SxObject }}>
                      <Locked button="Review" perm={perms.review_section} />
                    </Box>
                  )
                }
              />
            )}
          </OptionACard>
        );
      })}
    </Stack>
  );
}

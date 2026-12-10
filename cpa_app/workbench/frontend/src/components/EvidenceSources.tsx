import { Fragment } from "react";
import { Box, Chip, Link, Stack, Typography } from "@mui/material";
import OpenInNewIcon from "@mui/icons-material/OpenInNew";
import type { EvidenceItem } from "../api";

export function isSafeHttpUrl(url?: string | null): url is string {
  if (!url) return false;
  try {
    const u = new URL(url.trim());
    return u.protocol === "https:" || u.protocol === "http:";
  } catch {
    return false;
  }
}

const URL_RE = /(https?:\/\/[^\s)>,;]+)/g;

/** Renders plain text while turning any inline http(s) URLs into clickable external links. */
export function LinkifiedText({ text }: { text: string }) {
  const parts = text.split(URL_RE);
  return (
    <>
      {parts.map((part, i) =>
        isSafeHttpUrl(part) ? (
          <Link key={i} href={part} target="_blank" rel="noopener noreferrer" underline="hover" sx={{ wordBreak: "break-all" }}>
            {part}
            <OpenInNewIcon sx={{ fontSize: 12, ml: 0.3, verticalAlign: "middle" }} />
          </Link>
        ) : (
          <Fragment key={i}>{part}</Fragment>
        )
      )}
    </>
  );
}

/** Displays structured per-source verification evidence (clickable URLs for web/news hits, clear
 * source labels and citations for official/non-URL sources) with fallback to plain-text evidence_ref. */
export function EvidenceSources({
  items,
  sourcesSearched,
  fallbackText,
  compact = false,
}: {
  items?: EvidenceItem[] | null;
  sourcesSearched?: string[] | null;
  fallbackText?: string | null;
  compact?: boolean;
}) {
  const list = (items ?? []).filter((x) => x && (x.source || x.title || x.url || x.citation));
  const searched = (sourcesSearched ?? []).filter(Boolean);

  if (list.length === 0) {
    if (!fallbackText && searched.length === 0) return null;
    return (
      <Stack spacing={0.5} sx={{ mt: compact ? 0.5 : 0.75 }}>
        {fallbackText && (
          <Typography variant="caption" color="text.secondary" display="block" sx={{ wordBreak: "break-word" }}>
            <LinkifiedText text={fallbackText} />
          </Typography>
        )}
        {searched.length > 0 && (
          <Typography variant="caption" color="text.secondary" display="block">
            <b>Sources searched:</b> {searched.join(" · ")}
          </Typography>
        )}
      </Stack>
    );
  }

  // Group items by source while preserving original source order
  const groups: { source: string; entries: EvidenceItem[] }[] = [];
  const bySource = new Map<string, EvidenceItem[]>();
  for (const item of list) {
    const src = item.source || "External source";
    let bucket = bySource.get(src);
    if (!bucket) {
      bucket = [];
      bySource.set(src, bucket);
      groups.push({ source: src, entries: bucket });
    }
    bucket.push(item);
  }

  return (
    <Stack spacing={compact ? 0.75 : 1} sx={{ mt: compact ? 0.5 : 1 }}>
      {groups.map((g) => (
        <Box key={g.source} sx={{ borderLeft: 2, borderColor: "divider", pl: 1 }}>
          <Stack direction="row" spacing={0.5} alignItems="center" flexWrap="wrap" useFlexGap sx={{ mb: 0.25 }}>
            <Chip size="small" variant="outlined" label={g.source} sx={{ height: 20, fontSize: 11 }} />
            <Typography variant="caption" color="text.secondary">
              {g.entries.length} {g.entries.length === 1 ? "item" : "items"}
            </Typography>
          </Stack>
          <Stack spacing={0.4}>
            {g.entries.map((entry, idx) => {
              const hasUrl = isSafeHttpUrl(entry.url);
              return (
                <Box key={idx}>
                  {hasUrl ? (
                    <Link
                      href={entry.url!}
                      target="_blank"
                      rel="noopener noreferrer"
                      underline="hover"
                      variant="caption"
                      sx={{ display: "inline-flex", alignItems: "center", gap: 0.4, fontWeight: 500, wordBreak: "break-word" }}
                    >
                      <span>{entry.title || entry.url}</span>
                      <OpenInNewIcon sx={{ fontSize: 12, flexShrink: 0 }} />
                    </Link>
                  ) : (
                    <Typography variant="caption" display="block" sx={{ fontWeight: 500, wordBreak: "break-word" }}>
                      {entry.title}
                    </Typography>
                  )}
                  {(entry.citation || entry.date) && (
                    <Typography variant="caption" color="text.secondary" display="block" sx={{ wordBreak: "break-word" }}>
                      {[entry.citation, entry.date && !entry.title?.includes(entry.date) ? entry.date : null].filter(Boolean).join(" · ")}
                    </Typography>
                  )}
                </Box>
              );
            })}
          </Stack>
        </Box>
      ))}
      {searched.length > 0 && (
        <Typography variant="caption" color="text.secondary" display="block">
          <b>Sources searched:</b> {searched.join(" · ")}
        </Typography>
      )}
      {!compact && fallbackText && (
        <Typography variant="caption" color="text.secondary" display="block" sx={{ wordBreak: "break-word" }}>
          <b>Note:</b> <LinkifiedText text={fallbackText} />
        </Typography>
      )}
    </Stack>
  );
}

"""UK Sanctions List (merged OFSI + FCDO) streaming XML -> compact SQLite index & search.

Space & context efficiency:
- Streams GOV.UK `UK-Sanctions-List.xml` (~22 MB) through an incremental `XMLPullParser`, clearing
  every `<Designation>` immediately so raw XML is never kept on disk or in RAM.
- Stores only normalised names, aliases, and target metadata in a ~2 MB indexed SQLite database
  (`uk_sanctions.sqlite3`) inside the shared cache directory (`cpa_agents/.adk/cache`), which both
  `start.ps1` and `docker compose` (`external-adapters`) mount and share.
- Queries SQLite B-tree indexes (`norm_name`, `sorted_tokens`, `name_tokens`) and returns at most
  the top 3 matched target summaries (~200 bytes) so LLM context never receives raw XML or bulk lists.
"""
from __future__ import annotations

import os
import re
import sqlite3
import threading
import time
import xml.etree.ElementTree as ET
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable

import httpx

from ._http import cache_dir, make_client, norm_search_name, significant_tokens

PROVIDER_NAME = "UK Sanctions List (FCDO/OFSI)"
DEFAULT_URL = "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.xml"
DEFAULT_REFRESH_HOURS = 24.0
DB_FILENAME = "uk_sanctions.sqlite3"
STREAM_TIMEOUT = 60.0

_LOCK = threading.Lock()


def _local_tag(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _format_list_version(raw_date: str) -> str:
    s = (raw_date or "").strip()
    m = re.match(r"^(\d{2})/(\d{2})/(\d{4})$", s)
    if m:
        dd, mm, yyyy = m.groups()
        return f"UKSL-{yyyy}-{mm}-{dd}"
    return f"UKSL-{s}" if s else "UKSL-UNKNOWN"


def _extract_designation_names(el: ET.Element) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    names_parent = el.find("Names")
    if names_parent is None:
        return out
    for name_el in names_parent:
        if _local_tag(name_el.tag) != "Name":
            continue
        parts = []
        for idx in range(1, 7):
            val = (name_el.findtext(f"Name{idx}") or "").strip()
            if val:
                parts.append(val)
        full = re.sub(r"\s+", " ", " ".join(parts)).strip()
        if full:
            ntype = (name_el.findtext("NameType") or "Name").strip()
            out.append((full, ntype))
    return out


def _index_xml_chunks(chunks: Iterable[bytes], dst_db: Path, source_url: str, now_ts: float) -> str:
    conn = sqlite3.connect(str(dst_db))
    try:
        conn.execute("PRAGMA journal_mode = OFF")
        conn.execute("PRAGMA synchronous = OFF")
        conn.executescript(
            """
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE targets (
                unique_id TEXT PRIMARY KEY,
                ofsi_id TEXT,
                entity_type TEXT,
                primary_name TEXT,
                regime TEXT,
                sanctions_imposed TEXT
            );
            CREATE TABLE target_names (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                unique_id TEXT NOT NULL,
                raw_name TEXT NOT NULL,
                name_type TEXT NOT NULL,
                norm_name TEXT NOT NULL,
                sorted_tokens TEXT NOT NULL
            );
            CREATE TABLE name_tokens (
                token TEXT NOT NULL,
                name_id INTEGER NOT NULL
            );
            """
        )

        parser = ET.XMLPullParser(["start", "end"])
        root: ET.Element | None = None
        raw_date = ""
        designation_count = 0
        name_id = 0
        target_batch: list[tuple[str, str, str, str, str, str]] = []
        name_batch: list[tuple[int, str, str, str, str, str]] = []
        token_batch: list[tuple[str, int]] = []

        def flush_batches() -> None:
            if target_batch:
                conn.executemany("INSERT OR REPLACE INTO targets VALUES (?, ?, ?, ?, ?, ?)", target_batch)
                target_batch.clear()
            if name_batch:
                conn.executemany("INSERT INTO target_names VALUES (?, ?, ?, ?, ?, ?)", name_batch)
                name_batch.clear()
            if token_batch:
                conn.executemany("INSERT INTO name_tokens VALUES (?, ?)", token_batch)
                token_batch.clear()

        for chunk in chunks:
            if not chunk:
                continue
            parser.feed(chunk)
            for event, elem in parser.read_events():
                tag = _local_tag(elem.tag)
                if event == "start" and root is None:
                    root = elem
                    continue
                if event != "end":
                    continue
                if tag == "DateGenerated" and not raw_date:
                    raw_date = (elem.text or "").strip()
                    elem.clear()
                elif tag == "Designation":
                    uid = (elem.findtext("UniqueID") or "").strip()
                    names = _extract_designation_names(elem)
                    if uid and names:
                        ofsi_id = (elem.findtext("OFSIGroupID") or "").strip()
                        etype = (elem.findtext("IndividualEntityShip") or "").strip()
                        regime = (elem.findtext("RegimeName") or "").strip()
                        imposed = (elem.findtext("SanctionsImposed") or "").strip()
                        primary = next((n for n, nt in names if nt.lower() == "primary name"), names[0][0])
                        target_batch.append((uid, ofsi_id, etype, primary, regime, imposed))
                        designation_count += 1

                        seen_norms: set[str] = set()
                        for raw_name, ntype in names:
                            norm = norm_search_name(raw_name, strip_legal_suffix=True)
                            if not norm or norm in seen_norms:
                                continue
                            seen_norms.add(norm)
                            sig = significant_tokens(raw_name)
                            sorted_toks = " ".join(sorted(set(sig)))
                            name_id += 1
                            name_batch.append((name_id, uid, raw_name, ntype, norm, sorted_toks))
                            ranked_tokens = sorted({t for t in sig if len(t) >= 3}, key=len, reverse=True)[:4]
                            for tok in ranked_tokens:
                                token_batch.append((tok, name_id))

                        if len(target_batch) >= 500:
                            flush_batches()

                    elem.clear()
                    if root is not None:
                        del root[:]

        flush_batches()
        if designation_count == 0:
            raise ValueError("UK Sanctions XML stream contained zero designations")

        list_version = _format_list_version(raw_date)
        conn.executemany(
            "INSERT INTO meta VALUES (?, ?)",
            [
                ("list_version", list_version),
                ("fetched_at", str(now_ts)),
                ("source_url", source_url),
                ("designation_count", str(designation_count)),
            ],
        )
        conn.executescript(
            """
            CREATE INDEX idx_target_names_norm ON target_names(norm_name);
            CREATE INDEX idx_target_names_sorted ON target_names(sorted_tokens);
            CREATE INDEX idx_name_tokens_tok ON name_tokens(token);
            """
        )
        conn.commit()
        return list_version
    finally:
        conn.close()


def _db_meta(db_path: Path) -> dict[str, str] | None:
    if not db_path.is_file():
        return None
    try:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
        try:
            rows = conn.execute("SELECT key, value FROM meta").fetchall()
            return {k: v for k, v in rows} if rows else None
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def _atomic_replace(src: Path, dst: Path) -> None:
    for attempt in range(5):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.05 * (attempt + 1))


def ensure_index(*, transport: httpx.BaseTransport | None = None,
                 cache_folder: Path | None = None, now_fn=time.time) -> tuple[Path | None, str, bool]:
    """Ensure `uk_sanctions.sqlite3` exists and is fresh. Returns `(db_path, list_version, stale_cache)`."""
    cdir = cache_dir(cache_folder)
    db_path = cdir / DB_FILENAME
    refresh_hours = float(os.getenv("UK_SANCTIONS_REFRESH_HOURS") or DEFAULT_REFRESH_HOURS)
    ttl_seconds = max(60.0, refresh_hours * 3600.0)
    now = now_fn()

    meta = _db_meta(db_path)
    if meta:
        try:
            age = now - float(meta.get("fetched_at") or 0)
        except ValueError:
            age = ttl_seconds + 1
        if age < ttl_seconds:
            return db_path, meta.get("list_version", "UKSL-UNKNOWN"), False

    with _LOCK:
        meta = _db_meta(db_path)
        if meta:
            try:
                age = now - float(meta.get("fetched_at") or 0)
            except ValueError:
                age = ttl_seconds + 1
            if age < ttl_seconds:
                return db_path, meta.get("list_version", "UKSL-UNKNOWN"), False

        url = (os.getenv("UK_SANCTIONS_URL") or DEFAULT_URL).strip()
        local_xml_env = (os.getenv("UK_SANCTIONS_XML_PATH") or "").strip()
        local_xml = Path(local_xml_env) if local_xml_env else (cdir / "UK-Sanctions-List.xml")
        tmp_db = cdir / f"{DB_FILENAME}.tmp.{os.getpid()}.{threading.get_ident()}"
        try:
            if local_xml.is_file():
                def file_chunks(p: Path) -> Iterable[bytes]:
                    with p.open("rb") as fh:
                        while blk := fh.read(65536):
                            yield blk

                version = _index_xml_chunks(file_chunks(local_xml), tmp_db, str(local_xml), now)
            else:
                timeout = float(os.getenv("CPA_SANCTIONS_HTTP_TIMEOUT") or STREAM_TIMEOUT)
                with make_client(transport=transport, timeout=timeout) as client:
                    with client.stream("GET", url) as resp:
                        if resp.status_code != 200:
                            raise httpx.HTTPStatusError(
                                f"HTTP {resp.status_code}", request=resp.request, response=resp
                            )
                        version = _index_xml_chunks(resp.iter_bytes(65536), tmp_db, url, now)

            _atomic_replace(tmp_db, db_path)
            return db_path, version, False
        except (httpx.HTTPError, ET.ParseError, ValueError, sqlite3.Error, OSError):
            tmp_db.unlink(missing_ok=True)
            if meta:
                return db_path, meta.get("list_version", "UKSL-UNKNOWN"), True
            return None, "UNAVAILABLE", False


def _query_db(db_path: Path, party: str) -> list[dict[str, Any]]:
    q_norm = norm_search_name(party, strip_legal_suffix=True)
    if not q_norm:
        return []
    sig = significant_tokens(party)
    q_sorted = " ".join(sorted(set(sig)))

    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        exact_rows = conn.execute(
            """
            SELECT tn.unique_id, t.ofsi_id, tn.raw_name, t.primary_name, tn.name_type, t.regime, t.entity_type
            FROM target_names tn
            JOIN targets t ON t.unique_id = tn.unique_id
            WHERE tn.norm_name = ?
               OR (? != '' AND ? >= 2 AND tn.sorted_tokens = ?)
            LIMIT 10
            """,
            (q_norm, q_sorted, len(set(sig)), q_sorted),
        ).fetchall()

        matches_by_uid: dict[str, dict[str, Any]] = {}
        for uid, ofsi_id, raw_name, primary_name, name_type, regime, entity_type in exact_rows:
            matches_by_uid[uid] = {
                "unique_id": uid,
                "ofsi_id": ofsi_id,
                "matched_name": raw_name,
                "primary_name": primary_name,
                "name_type": name_type,
                "entity_type": entity_type,
                "regime": regime,
                "score": 1.0,
            }
        if matches_by_uid:
            return list(matches_by_uid.values())[:3]

        # Require >= 2 significant tokens for fuzzy matching to avoid single-word false alarms
        probe_tokens = sorted({t for t in sig if len(t) >= 3}, key=len, reverse=True)[:3]
        if len(sig) < 2 or not probe_tokens:
            return []

        placeholders = ",".join("?" for _ in probe_tokens)
        cand_rows = conn.execute(
            f"""
            SELECT DISTINCT tn.unique_id, t.ofsi_id, tn.raw_name, t.primary_name,
                            tn.name_type, t.regime, t.entity_type, tn.norm_name, tn.sorted_tokens
            FROM name_tokens nt
            JOIN target_names tn ON tn.id = nt.name_id
            JOIN targets t ON t.unique_id = tn.unique_id
            WHERE nt.token IN ({placeholders})
            LIMIT 250
            """,
            probe_tokens,
        ).fetchall()

        for uid, ofsi_id, raw_name, primary_name, name_type, regime, entity_type, r_norm, r_sorted in cand_rows:
            s1 = SequenceMatcher(None, q_norm, r_norm).ratio()
            s2 = SequenceMatcher(None, q_sorted, r_sorted).ratio() if (q_sorted and r_sorted) else 0.0
            score = max(s1, s2)
            if score >= 0.90:
                prev = matches_by_uid.get(uid)
                if prev is None or score > prev["score"]:
                    matches_by_uid[uid] = {
                        "unique_id": uid,
                        "ofsi_id": ofsi_id,
                        "matched_name": raw_name,
                        "primary_name": primary_name,
                        "name_type": name_type,
                        "entity_type": entity_type,
                        "regime": regime,
                        "score": round(score, 3),
                    }

        ranked = sorted(matches_by_uid.values(), key=lambda m: m["score"], reverse=True)
        return ranked[:3]
    finally:
        conn.close()


def lookup(party: str, *, transport: httpx.BaseTransport | None = None,
           cache_folder: Path | None = None, now_fn=time.time) -> dict[str, Any]:
    """Screen `party` against the locally indexed UK Sanctions List SQLite database."""
    db_path, list_version, stale_cache = ensure_index(
        transport=transport, cache_folder=cache_folder, now_fn=now_fn
    )
    if db_path is None:
        return {
            "result": "unavailable",
            "list_version": "UNAVAILABLE",
            "matches": [],
            "provider": PROVIDER_NAME,
        }

    try:
        matches = _query_db(db_path, party or "")
    except sqlite3.Error:
        return {
            "result": "unavailable",
            "list_version": list_version,
            "matches": [],
            "provider": PROVIDER_NAME,
        }

    out: dict[str, Any] = {
        "result": "potential_match" if matches else "clear",
        "list_version": list_version,
        "matches": matches,
        "provider": PROVIDER_NAME,
        "source_url": "https://www.gov.uk/government/publications/the-uk-sanctions-list",
    }
    if stale_cache:
        out["stale_cache"] = True
    return out

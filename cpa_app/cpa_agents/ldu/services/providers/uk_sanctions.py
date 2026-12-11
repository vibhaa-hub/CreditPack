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

import json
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
SCHEMA_VERSION = "2"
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


def normalise_dob_prefix(raw: str | None) -> str:
    """Normalise UK Sanctions / Companies House / ISO DOB strings into `YYYY-MM-DD`, `YYYY-MM`, or `YYYY`."""
    s = (str(raw or "")).strip()
    if not s:
        return ""
    s = s.split("T", 1)[0].strip()
    # DD/MM/YYYY (with optional 00 day/month placeholders used in sanctions XML)
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", s)
    if m:
        dd, mm, yyyy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1850 <= yyyy <= 2100:
            if mm == 0:
                return f"{yyyy:04d}"
            if dd == 0:
                return f"{yyyy:04d}-{mm:02d}"
            return f"{yyyy:04d}-{mm:02d}-{dd:02d}"
    # MM/YYYY
    m = re.match(r"^(\d{1,2})/(\d{4})$", s)
    if m:
        mm, yyyy = int(m.group(1)), int(m.group(2))
        if 1850 <= yyyy <= 2100:
            return f"{yyyy:04d}-{mm:02d}" if mm > 0 else f"{yyyy:04d}"
    # YYYY-MM-DD or YYYY-MM or YYYY
    m = re.match(r"^(\d{4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?$", s)
    if m:
        yyyy = int(m.group(1))
        mm = int(m.group(2)) if m.group(2) is not None else 0
        dd = int(m.group(3)) if m.group(3) is not None else 0
        if 1850 <= yyyy <= 2100:
            if mm == 0:
                return f"{yyyy:04d}"
            if dd == 0:
                return f"{yyyy:04d}-{mm:02d}"
            return f"{yyyy:04d}-{mm:02d}-{dd:02d}"
    # Fallback: standalone 4-digit year anywhere in text (e.g. "circa 1966")
    m = re.search(r"\b(19\d{2}|20\d{2})\b", s)
    return m.group(1) if m else ""


def dobs_conflict(party_dob: str | None, target_dobs: Iterable[str] | None) -> bool:
    """True only when both sides have at least one valid DOB and EVERY listed target DOB differs from
    the party's DOB at their finest shared precision (`YYYY-MM-DD`, `YYYY-MM`, or `YYYY`)."""
    p = normalise_dob_prefix(party_dob)
    if not p:
        return False
    norm_targets = [d for d in (normalise_dob_prefix(x) for x in (target_dobs or [])) if d]
    if not norm_targets:
        return False
    for td in norm_targets:
        plen = 10 if (len(p) >= 10 and len(td) >= 10) else (7 if (len(p) >= 7 and len(td) >= 7) else 4)
        if p[:plen] == td[:plen]:
            return False
    return True


def type_conflicts(individual: bool | None, target_entity_type: str | None) -> bool:
    """True when party type (`Individual` vs `Entity`) conflicts with the designation's type."""
    if individual is None:
        return False
    et = (target_entity_type or "").strip().lower()
    if not et:
        return False
    if individual is True:
        return et in ("entity", "ship")
    return et == "individual"


def _extract_designation_dobs(el: ET.Element) -> list[str]:
    found: list[str] = []
    for sub in el.iter():
        if _local_tag(sub.tag) in ("DOB", "DateOfBirth", "YearOfBirth"):
            norm = normalise_dob_prefix(sub.text)
            if norm and norm not in found:
                found.append(norm)
    return found


def _extract_designation_nationalities(el: ET.Element) -> list[str]:
    found: list[str] = []
    for parent in el.iter():
        if _local_tag(parent.tag) == "Nationalities":
            for sub in parent.iter():
                if sub is parent:
                    continue
                if _local_tag(sub.tag) in ("Nationality", "Country") or len(sub) == 0:
                    val = (sub.text or "").strip()
                    if val and val not in found:
                        found.append(val)
    return found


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
                sanctions_imposed TEXT,
                dobs_json TEXT,
                nationalities_json TEXT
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
        target_batch: list[tuple[str, str, str, str, str, str, str, str]] = []
        name_batch: list[tuple[int, str, str, str, str, str]] = []
        token_batch: list[tuple[str, int]] = []

        def flush_batches() -> None:
            if target_batch:
                conn.executemany("INSERT OR REPLACE INTO targets VALUES (?, ?, ?, ?, ?, ?, ?, ?)", target_batch)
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
                        dobs = _extract_designation_dobs(elem)
                        nats = _extract_designation_nationalities(elem)
                        target_batch.append((
                            uid, ofsi_id, etype, primary, regime, imposed,
                            json.dumps(dobs), json.dumps(nats),
                        ))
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
                ("schema_version", SCHEMA_VERSION),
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
    if meta and meta.get("schema_version") == SCHEMA_VERSION:
        try:
            age = now - float(meta.get("fetched_at") or 0)
        except ValueError:
            age = ttl_seconds + 1
        if age < ttl_seconds:
            return db_path, meta.get("list_version", "UKSL-UNKNOWN"), False

    with _LOCK:
        meta = _db_meta(db_path)
        if meta and meta.get("schema_version") == SCHEMA_VERSION:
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


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        return [str(x) for x in data if x] if isinstance(data, list) else []
    except (ValueError, TypeError):
        return []


def _enrich_match(base: dict[str, Any], dobs_json: str | None, nats_json: str | None) -> dict[str, Any]:
    dobs = _parse_json_list(dobs_json)
    nats = _parse_json_list(nats_json)
    if dobs:
        base["dobs"] = dobs
        base["dob"] = dobs[0]
    if nats:
        base["nationalities"] = nats
    return base


def _query_db_single(conn: sqlite3.Connection, party: str, has_v2_cols: bool) -> list[dict[str, Any]]:
    q_norm = norm_search_name(party, strip_legal_suffix=True)
    if not q_norm:
        return []
    sig = significant_tokens(party)
    q_sorted = " ".join(sorted(set(sig)))
    extra_cols = ", t.dobs_json, t.nationalities_json" if has_v2_cols else ", '[]', '[]'"

    exact_rows = conn.execute(
        f"""
        SELECT tn.unique_id, t.ofsi_id, tn.raw_name, t.primary_name, tn.name_type, t.regime, t.entity_type{extra_cols}
        FROM target_names tn
        JOIN targets t ON t.unique_id = tn.unique_id
        WHERE tn.norm_name = ?
           OR (? != '' AND ? >= 2 AND tn.sorted_tokens = ?)
        LIMIT 10
        """,
        (q_norm, q_sorted, len(set(sig)), q_sorted),
    ).fetchall()

    matches_by_uid: dict[str, dict[str, Any]] = {}
    for uid, ofsi_id, raw_name, primary_name, name_type, regime, entity_type, dobs_j, nats_j in exact_rows:
        matches_by_uid[uid] = _enrich_match({
            "unique_id": uid,
            "ofsi_id": ofsi_id,
            "matched_name": raw_name,
            "primary_name": primary_name,
            "name_type": name_type,
            "entity_type": entity_type,
            "regime": regime,
            "score": 1.0,
        }, dobs_j, nats_j)
    if matches_by_uid:
        return list(matches_by_uid.values())[:5]

    probe_tokens = sorted({t for t in sig if len(t) >= 3}, key=len, reverse=True)[:3]
    if len(sig) < 2 or not probe_tokens:
        return []

    placeholders = ",".join("?" for _ in probe_tokens)
    cand_rows = conn.execute(
        f"""
        SELECT DISTINCT tn.unique_id, t.ofsi_id, tn.raw_name, t.primary_name,
                        tn.name_type, t.regime, t.entity_type, tn.norm_name, tn.sorted_tokens{extra_cols}
        FROM name_tokens nt
        JOIN target_names tn ON tn.id = nt.name_id
        JOIN targets t ON t.unique_id = tn.unique_id
        WHERE nt.token IN ({placeholders})
        LIMIT 250
        """,
        probe_tokens,
    ).fetchall()

    for uid, ofsi_id, raw_name, primary_name, name_type, regime, entity_type, r_norm, r_sorted, dobs_j, nats_j in cand_rows:
        s1 = SequenceMatcher(None, q_norm, r_norm).ratio()
        s2 = SequenceMatcher(None, q_sorted, r_sorted).ratio() if (q_sorted and r_sorted) else 0.0
        score = max(s1, s2)
        if score >= 0.90:
            prev = matches_by_uid.get(uid)
            if prev is None or score > prev["score"]:
                matches_by_uid[uid] = _enrich_match({
                    "unique_id": uid,
                    "ofsi_id": ofsi_id,
                    "matched_name": raw_name,
                    "primary_name": primary_name,
                    "name_type": name_type,
                    "entity_type": entity_type,
                    "regime": regime,
                    "score": round(score, 3),
                }, dobs_j, nats_j)

    ranked = sorted(matches_by_uid.values(), key=lambda m: m["score"], reverse=True)
    return ranked[:5]


def _query_db(db_path: Path, names: list[str], *, individual: bool | None = None) -> list[dict[str, Any]]:
    conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(targets)").fetchall()}
        has_v2 = "dobs_json" in cols and "nationalities_json" in cols
        merged: dict[str, dict[str, Any]] = {}
        for name in names:
            for m in _query_db_single(conn, name, has_v2):
                if type_conflicts(individual, m.get("entity_type")):
                    continue
                uid = m["unique_id"]
                if uid not in merged or m["score"] > merged[uid]["score"]:
                    merged[uid] = m
        return sorted(merged.values(), key=lambda m: m["score"], reverse=True)[:3]
    finally:
        conn.close()


def lookup(party: str | dict[str, Any], *, identity: dict[str, Any] | None = None,
           transport: httpx.BaseTransport | None = None,
           cache_folder: Path | None = None, now_fn=time.time) -> dict[str, Any]:
    """Screen `party` (and any aliases, DOB, and party type in `identity`) against the locally
    indexed UK Sanctions List SQLite database."""
    who = dict(party) if isinstance(party, dict) else dict(identity or {})
    primary_name = (party if isinstance(party, str) else who.get("name")) or ""
    aliases = [str(a).strip() for a in (who.get("aliases") or []) if a and str(a).strip()]
    query_names: list[str] = []
    for candidate in [primary_name, *aliases]:
        if candidate and candidate not in query_names:
            query_names.append(candidate)
    individual = who["individual"] if "individual" in who and who["individual"] is not None else None
    dob = who.get("dob")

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
        raw_matches = _query_db(db_path, query_names, individual=individual)
    except sqlite3.Error:
        return {
            "result": "unavailable",
            "list_version": list_version,
            "matches": [],
            "provider": PROVIDER_NAME,
        }

    kept = [
        m for m in raw_matches
        if not dobs_conflict(dob, m.get("dobs") or ([m["dob"]] if m.get("dob") else []))
    ]
    dob_excluded = bool(raw_matches) and not kept

    out: dict[str, Any] = {
        "result": "potential_match" if kept else "clear",
        "list_version": list_version,
        "matches": kept,
        "provider": PROVIDER_NAME,
        "source_url": "https://www.gov.uk/government/publications/the-uk-sanctions-list",
    }
    if dob_excluded:
        out["dob_excluded"] = True
    if stale_cache:
        out["stale_cache"] = True
    return out

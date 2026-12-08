"""Capabilities (CAP-nn) parsed from AST.md, and their coverage by the LDU manifest.

A capability is what the business needs done; it is not deployed itself. LDUs serve capabilities.
AST.md lives at the repository root and is not shipped in the Docker image, so this is a development
and CI check (tests, archmap, impact), never a service startup check."""
import os
import re
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[3] / "AST.md"
_HEADING = re.compile(r"^\S*\s*\[(CAP-\d+)\]\s+(\w+).*?Domain:\s*([^)]+)\)")


def ast_path() -> Path:
    return Path(os.getenv("CPA_AST_PATH") or DEFAULT_PATH)


def parse(text: str) -> dict:
    """{CAP-id: {"name", "domain"}} from the `[CAP-nn] Name (… | Domain: …)` headings."""
    caps = {}
    for line in text.splitlines():
        m = _HEADING.match(line)
        if m:
            caps[m.group(1)] = {"name": m.group(2), "domain": m.group(3).strip()}
    return caps


def load(path: str | Path | None = None) -> dict:
    return parse(Path(path or ast_path()).read_text(encoding="utf-8"))


def coverage_problems(manifest, caps: dict) -> list[str]:
    """Manifest capabilities that AST.md does not define, and AST.md capabilities no LDU serves."""
    problems = []
    served = set()
    for ldu in manifest.ldus.values():
        for cap in ldu.capabilities:
            served.add(cap)
            if cap not in caps:
                problems.append(f"LDU {ldu.name} names unknown capability {cap}")
    problems += [f"capability {cap} is not served by any LDU" for cap in sorted(set(caps) - served)]
    return problems

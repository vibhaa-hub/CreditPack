"""The LDU manifest: which Least Deployable Unit hosts each agent or component.

Loaded from manifest.yaml (override the path with CPA_LDU_MANIFEST). `check_agents` is the
startup check every process runs after building agents: each built agent must be in exactly
one active agent LDU, and every agent the manifest names must exist.

Naming rules (checked on load), so the three levels never read alike:
  capability  CAP-nn, from AST.md                      e.g. CAP-02
  LDU         kebab-case domain name, never 'agent'    e.g. evidence, due-diligence
  agent       snake_case ending in _agent              e.g. document_ingestion_agent"""
import os
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import yaml

DEFAULT_PATH = Path(__file__).with_name("manifest.yaml")
KINDS = ("agent", "api", "worker", "static")
STATUSES = ("active", "planned")

AGENT_NAME = re.compile(r"^[a-z][a-z0-9_]*_agent$")
LDU_NAME = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
CAPABILITY_ID = re.compile(r"^CAP-\d{2}$")

# Names before the rename-capabilities-ldus-agents change. Audit events are hash-chained and keep the
# names they were written with; readers of history map them through these tables. Never extend them.
LEGACY_AGENT_NAMES = {old: f"{old}_agent" for old in (
    "intake_classifier", "entity_structure", "document_ingestion", "gap_consolidator", "bureau_external",
    "dd_sanctions", "dd_identity", "dd_adverse_media", "dd_summary", "financial_analysis",
    "nd_business_background", "nd_management_assessment", "nd_conduct_performance", "nd_security_esg",
    "nd_critic", "pack_request", "pack_validation", "pack_transmit", "post_approval")}
LEGACY_LDU_NAMES = {f"{new}-agent": new for new in (
    "intake", "entity", "evidence", "master-data", "due-diligence", "financial", "narrative", "pack",
    "post-approval")}


def current_agent_name(name: str) -> str:
    """An agent's current name, given a name it may have been recorded under before the rename."""
    return LEGACY_AGENT_NAMES.get(name, name)


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class Ldu:
    name: str
    kind: str
    status: str
    capabilities: tuple = ()        # CAP-nn IDs from AST.md
    agents: tuple = ()
    components: tuple = ()
    parallel: tuple = ()
    tool_modules: tuple = ()
    shared_tools: tuple = ()
    concurrency: int = 4
    max_attempts: int = 4
    model: str | None = None

    @property
    def active(self) -> bool:
        return self.status == "active"


@dataclass(frozen=True)
class Manifest:
    version: int
    ldus: dict = field(default_factory=dict)        # name -> Ldu

    def ldu(self, name: str) -> Ldu:
        if name not in self.ldus:
            raise ManifestError(f"unknown LDU: {name}")
        return self.ldus[name]

    def ldu_of(self, agent: str) -> Ldu:
        for u in self.ldus.values():
            if agent in u.agents:
                return u
        raise ManifestError(f"agent {agent} is not assigned to any LDU")

    @property
    def parallel_agents(self) -> frozenset:
        return frozenset(a for u in self.ldus.values() for a in u.parallel)

    @property
    def tool_owner(self) -> dict:
        """Tool module -> owning LDU name."""
        return {mod: u.name for u in self.ldus.values() for mod in u.tool_modules}

    @property
    def assigned_agents(self) -> list:
        return [a for u in self.ldus.values() if u.kind == "agent" and u.active for a in u.agents]


def parse(data: dict) -> Manifest:
    if not isinstance(data, dict) or not isinstance(data.get("ldus"), dict):
        raise ManifestError("manifest must have an 'ldus' mapping")
    ldus = {}
    for name, d in data["ldus"].items():
        d = d or {}
        if "ast_units" in d:
            raise ManifestError(f"LDU {name}: 'ast_units' was renamed to 'capabilities' (CAP-nn IDs)")
        kind, status = d.get("kind"), d.get("status", "active")
        if kind not in KINDS:
            raise ManifestError(f"LDU {name}: kind must be one of {KINDS}, got {kind!r}")
        if status not in STATUSES:
            raise ManifestError(f"LDU {name}: status must be one of {STATUSES}, got {status!r}")
        agents = tuple(d.get("agents") or ())
        if agents and kind != "agent":
            raise ManifestError(f"LDU {name}: only agent LDUs can host agents")
        parallel = tuple(d.get("parallel") or ())
        stray = [a for a in parallel if a not in agents]
        if stray:
            raise ManifestError(f"LDU {name}: parallel agents not hosted here: {', '.join(stray)}")
        tool_modules, shared_tools = tuple(d.get("tool_modules") or ()), tuple(d.get("shared_tools") or ())
        if (tool_modules or shared_tools) and kind != "agent":
            raise ManifestError(f"LDU {name}: only agent LDUs can own tool modules")
        if shared_tools and not tool_modules:
            raise ManifestError(f"LDU {name}: shared_tools needs tool_modules")
        conc, attempts = d.get("concurrency", 4), d.get("max_attempts", 4)
        if not isinstance(conc, int) or conc < 1:
            raise ManifestError(f"LDU {name}: concurrency must be a positive integer")
        if not isinstance(attempts, int) or attempts < 1:
            raise ManifestError(f"LDU {name}: max_attempts must be a positive integer")
        ldus[name] = Ldu(name=name, kind=kind, status=status, capabilities=tuple(d.get("capabilities") or ()),
                         agents=agents, components=tuple(d.get("components") or ()), parallel=parallel,
                         tool_modules=tool_modules, shared_tools=shared_tools,
                         concurrency=conc, max_attempts=attempts, model=d.get("model"))
    m = Manifest(version=int(data.get("version", 1)), ldus=ldus)
    seen: dict = {}
    for u in ldus.values():
        for a in u.agents:
            if a in seen:
                raise ManifestError(f"agent {a} is assigned to more than one LDU: {seen[a]}, {u.name}")
            seen[a] = u.name
    owners: dict = {}
    for u in ldus.values():
        for mod in u.tool_modules:
            if mod in owners:
                raise ManifestError(f"tool module {mod} is owned by more than one LDU: {owners[mod]}, {u.name}")
            owners[mod] = u.name
    problems = naming_problems({u.name: {"agents": u.agents, "capabilities": u.capabilities} for u in ldus.values()})
    if problems:
        raise ManifestError("; ".join(problems))
    return m


def naming_problems(ldus: dict) -> list[str]:
    """Names that break the rules in the module docstring, each named. `ldus` maps LDU name to a
    dict with "agents" and "capabilities" (the manifest here, the architecture map in impact.py)."""
    out = []
    agents = {a for u in ldus.values() for a in u.get("agents", ())}
    for name, u in ldus.items():
        if not LDU_NAME.match(name) or "agent" in name:
            hint = f" (use {LEGACY_LDU_NAMES[name]})" if name in LEGACY_LDU_NAMES else ""
            out.append(f"LDU name {name}: LDU names are kebab-case and do not contain 'agent'{hint}")
        if name in agents:
            out.append(f"LDU name {name} is also an agent name")
        for a in u.get("agents", ()):
            if not AGENT_NAME.match(a):
                out.append(f"agent name {a} (LDU {name}): agent names are snake_case and end in _agent")
        for cap in u.get("capabilities", ()):
            if not CAPABILITY_ID.match(str(cap)):
                out.append(f"LDU {name}: capability {cap} is not of the form CAP-nn")
    return out


def load(path: str | Path | None = None) -> Manifest:
    p = Path(path or os.getenv("CPA_LDU_MANIFEST") or DEFAULT_PATH)
    return parse(yaml.safe_load(p.read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def get_manifest() -> Manifest:
    return load()


def check_agents(built: list | set | dict, manifest: Manifest | None = None) -> None:
    """Startup check: raise ManifestError naming every unassigned or unknown agent."""
    m = manifest or get_manifest()
    built = set(built)
    planned = [a for u in m.ldus.values() if not u.active for a in u.agents]
    if planned:
        raise ManifestError(f"agents assigned to a planned LDU: {', '.join(sorted(planned))}")
    assigned = set(m.assigned_agents)
    missing = sorted(built - assigned)
    unknown = sorted(assigned - built)
    problems = []
    if missing:
        problems.append(f"agents not assigned to any LDU: {', '.join(missing)}")
    if unknown:
        problems.append(f"agents in the manifest but not built: {', '.join(unknown)}")
    if problems:
        raise ManifestError("; ".join(problems))


def check_tools(manifest: Manifest | None = None, tools_by_module: dict | None = None) -> None:
    """Each `shared_tools` entry must be a tool defined in one of that LDU's tool modules.
    `tools_by_module` (module -> tool names) defaults to the functions in cpa_agents.tools.BY_SPECIALIST."""
    m = manifest or get_manifest()
    if tools_by_module is None:
        from ..tools import BY_SPECIALIST
        tools_by_module = {}
        for tools in BY_SPECIALIST.values():
            for t in tools:
                tools_by_module.setdefault(t.__module__.rsplit(".", 1)[-1], set()).add(t.__name__)
    problems = []
    for u in m.ldus.values():
        own = set().union(*(tools_by_module.get(mod, set()) for mod in u.tool_modules)) if u.tool_modules else set()
        problems += [f"LDU {u.name}: shared tool {t} is not a tool of its modules" for t in u.shared_tools if t not in own]
    if problems:
        raise ManifestError("; ".join(problems))

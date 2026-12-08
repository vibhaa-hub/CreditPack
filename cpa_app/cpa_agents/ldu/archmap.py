"""As-is architecture map (architecture-map spec, design D1): one deterministic JSON record of the
system as the code stands, checked in next to the LDU manifest and kept honest by a drift test.

    python -m cpa_agents.ldu.archmap --write    regenerate cpa_agents/ldu/architecture_map.json
    python -m cpa_agents.ldu.archmap --check    exit 1 if the checked-in map differs from the code
    python -m cpa_agents.ldu.archmap --html [PATH]   write the map, as generated from the code now, as one
                                                 HTML page (default architecture_view.html; not checked in)

Needs AST.md (repo root, or CPA_AST_PATH), so it is a development/CI tool, not part of any LDU."""
import argparse
import ast
import json
import sys
from pathlib import Path

import yaml

from . import capabilities
from .manifest import get_manifest
from .stateaccess import scan_file

PKG = Path(__file__).resolve().parents[1]                  # cpa_agents/
APP = PKG.parent                                           # cpa_app/
MAP_PATH = Path(__file__).with_name("architecture_map.json")
REGENERATE = "python -m cpa_agents.ldu.archmap --write"
HTML_DEFAULT = "architecture_view.html"
GATE_RULES = ("R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8")
POLICY_META = {"version", "owner"}


def _node_name(n) -> str:
    return getattr(n, "name", None) or getattr(n, "__name__", None) or repr(n)


def _node_kind(n) -> str:
    t = type(n).__name__
    if _node_name(n) == "__START__":
        return "start"
    return {"LlmAgent": "agent", "Agent": "agent", "Workflow": "workflow", "JoinNode": "join"}.get(
        t, "function" if callable(n) else t.lower())


def workflow_graph(wf) -> dict:
    """Nodes (name -> kind) and edges [from, to, condition] in graph order, from a Workflow's chains."""
    nodes, edges = {}, []

    def add(n):
        nodes.setdefault(_node_name(n), _node_kind(n))

    def link(a, b, cond=None):
        for x in (a if isinstance(a, tuple) else (a,)):
            if isinstance(b, dict):
                for c, y in b.items():
                    link(x, y, c)
                continue
            for y in (b if isinstance(b, tuple) else (b,)):
                add(x)
                add(y)
                e = [_node_name(x), _node_name(y), cond]
                if e not in edges:
                    edges.append(e)

    for chain in wf.edges:
        for a, b in zip(chain, chain[1:]):
            link(a, b)
    return {"nodes": nodes, "edges": edges}


def _policy_params(data: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in (data or {}).items():
        if not prefix and k in POLICY_META:
            continue
        key = f"{prefix}{k}"
        if isinstance(v, dict) and v:
            out.update(_policy_params(v, key + "."))
        else:
            out[key] = {"configured": v is not None and v != {}}
    return out


def _endpoints(path: Path) -> list:
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for d in node.decorator_list:
                if isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute) and \
                        d.func.attr in ("get", "post", "put", "patch", "delete") and d.args and \
                        isinstance(d.args[0], ast.Constant):
                    out.append({"method": d.func.attr.upper(), "path": d.args[0].value, "handler": node.name})
    return sorted(out, key=lambda e: (e["path"], e["method"]))


def generate() -> dict:
    from ..mesh import agents as agents_mod
    from ..mesh.orchestrator import build_workflows
    from workbench import permissions as perm

    manifest = get_manifest()
    wfs = build_workflows()
    built = wfs.pop("agents")
    owner = manifest.tool_owner

    # ---- tools: owner, users, state access ----
    scans: dict = {}
    tools: dict = {}
    agents: dict = {}
    for name in sorted(built):
        ag = built[name]
        tool_ids = []
        for t in ag.tools:
            mod = t.__module__.rsplit(".", 1)[-1]
            tid = f"{mod}.{t.__name__}"
            tool_ids.append(tid)
            acc = scans.setdefault(mod, scan_file(PKG / "tools" / f"{mod}.py"))[t.__name__]
            entry = tools.setdefault(tid, {"name": t.__name__, "module": mod, "owner_ldu": owner.get(mod),
                                           "used_by": [], **acc.as_dict()})
            entry["used_by"].append(name)
        ldu = manifest.ldu_of(name)
        spec = agents_mod.SPEC.get(name, {})
        writes = sorted({k for tid in tool_ids for k in tools[tid]["writes"]})
        # writes through append()/wkey() land in `<key>@<agent>` only for agents the manifest marks parallel
        pwrites = sorted({k for tid in tool_ids for k in tools[tid]["partitioned_writes"]}) \
            if name in ldu.parallel else []
        agents[name] = {"ldu": ldu.name, "skill": spec.get("skill"), "section": spec.get("section"),
                        "tool_group": spec.get("tool_group"), "tools": sorted(tool_ids),
                        "reads": sorted(agents_mod.READS.get(name, ())), "writes": writes,
                        "partitioned_writes": pwrites,
                        "output_key": getattr(ag, "output_key", None), "parallel": name in ldu.parallel}

    # ---- gate ----
    gate_acc = scan_file(PKG / "rules" / "gate.py")["evaluate"]
    gate = {"rules": list(GATE_RULES), "reads": sorted(gate_acc.reads)}

    # ---- state keys ----
    state: dict = {}

    def sk(k):
        return state.setdefault(k, {"written_by_tools": [], "read_by_tools": [], "written_by_agents": [],
                                    "read_by_agents": [], "read_by_gate": False})
    for tid, t in tools.items():
        for k in t["writes"]:
            sk(k)["written_by_tools"].append(tid)
        for k in t["reads"]:
            sk(k)["read_by_tools"].append(tid)
    for name, a in agents.items():
        for k in a["writes"]:
            sk(k)["written_by_agents"].append(name)
        for k in a["reads"]:
            sk(k)["read_by_agents"].append(name)
    for k in gate["reads"]:
        sk(k)["read_by_gate"] = True
    for v in state.values():
        for f in ("written_by_tools", "read_by_tools", "written_by_agents", "read_by_agents"):
            v[f] = sorted(set(v[f]))

    for t in tools.values():
        t["used_by"] = sorted(t["used_by"])

    return {
        "about": f"As-is architecture, generated from the code. Do not edit by hand: run `{REGENERATE}`.",
        "capabilities": capabilities.load(),
        "ldus": {n: {"kind": u.kind, "status": u.status, "capabilities": list(u.capabilities), "agents": list(u.agents),
                     "components": list(u.components), "tool_modules": list(u.tool_modules),
                     "shared_tools": list(u.shared_tools), "parallel": list(u.parallel),
                     "concurrency": u.concurrency, "max_attempts": u.max_attempts, "model": u.model}
                 for n, u in manifest.ldus.items()},
        "agents": agents,
        "workflows": {n: workflow_graph(w) for n, w in wfs.items()},
        "tools": tools,
        "state_keys": state,
        "gate": gate,
        "roles": dict(perm.ROLES),
        "human_actions": {a: {"roles": list(r), "pack_edit": a in perm.PACK_EDITS} for a, r in perm.ACTIONS.items()},
        "policy": _policy_params(yaml.safe_load((PKG / "policy.yaml").read_text(encoding="utf-8"))),
        "endpoints": _endpoints(APP / "workbench" / "app.py"),
    }


def dumps(m: dict) -> str:
    return json.dumps(m, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def load_checked_in(path: Path = MAP_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--write", action="store_true", help="regenerate the checked-in map")
    g.add_argument("--check", action="store_true", help="exit 1 if the checked-in map is stale")
    g.add_argument("--html", nargs="?", const=HTML_DEFAULT, metavar="PATH",
                   help=f"write the architecture view as one HTML page (default {HTML_DEFAULT})")
    args = p.parse_args(argv)
    if args.html:
        from .archview import render
        out = Path(args.html)
        out.write_text(render(json.loads(dumps(generate()))), encoding="utf-8", newline="\n")
        print(f"wrote {out.resolve()}")
        return 0
    text = dumps(generate())
    if args.write:
        MAP_PATH.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {MAP_PATH}")
        return 0
    current = MAP_PATH.read_text(encoding="utf-8") if MAP_PATH.exists() else ""
    if current != text:
        print(f"architecture map is stale: run `{REGENERATE}`", file=sys.stderr)
        return 1
    print("architecture map is up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())

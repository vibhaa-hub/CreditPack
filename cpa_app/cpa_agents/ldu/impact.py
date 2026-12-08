"""Impact report (architecture-map spec, design D5-D7): what a proposed agent, LDU or tool would
overlap with, break, or require you to touch, worked out against the as-is architecture map.

    python -m cpa_agents.ldu.impact proposal.yaml [--json]   apply a proposal to the checked-in map
    python -m cpa_agents.ldu.impact [--json]                 compare the working tree with the checked-in map

With --since <ref>, the base is the map committed at that git ref instead of the checked-in one.
Exit status 1 when there are conflicts, 2 when --since cannot read the ref, else 0. Proposal format: see `PROPOSAL_HELP` below."""
import argparse
import copy
import json
import sys
from pathlib import Path

import yaml

from .manifest import AGENT_NAME, CAPABILITY_ID, LDU_NAME, naming_problems

PROPOSAL_HELP = """\
capabilities:                    # optional: new capabilities being added to AST.md
  - {id: CAP-13, name: ValuationUnit, domain: DOM-03 Credit Analysis}
ldus:
  - {name: valuation, kind: agent, status: active, capabilities: [CAP-05, CAP-13], tool_modules: [valuation],
     reason: "own model and scaling, apart from financial"}   # optional: why build new, not reuse (see Reuse)
tools:
  - {name: record_valuation, module: valuation, reads: [security], writes: [valuations], partitioned: false}
agents:
  - name: valuation_check_agent
    reason: "valuation is a separate review step from financial spreading"
    ldu: valuation
    capabilities: [CAP-05]         # merged into the LDU's capabilities
    skill: cpa-valuation
    tools: [record_valuation, read_table]
    reads: [security, documents]
    writes: [valuations]          # in addition to what its tools write
    parallel: false               # true = writes through append()/wkey() go to its own partition
    place: {workflow: preparation, after: financial_analysis_agent}   # or {workflow: ..., parallel_with: <node>}
    change: false                 # true = this modifies an existing agent of the same name
human_actions:
  - {name: authorise_valuation, roles: [credit_manager]}
policy: [valuation_max_age_days]
"""

DOC = "architecture doc (Claude Doc, see ARCHITECTURE.md)"


# ---------------------------------------------------------------- graph and concurrency
def top_level_workflows(m: dict) -> list[str]:
    nested = {n for g in m["workflows"].values() for n, k in g["nodes"].items() if k == "workflow"}
    return sorted(w for w in m["workflows"] if w not in nested)


def flatten(m: dict, wf: str, prefix: str = "") -> tuple[dict, list]:
    """Nodes and edges of `wf` with sub-workflow nodes expanded into their own nodes."""
    g = m["workflows"][wf]
    nodes, edges, entry, exits = {}, [], {}, {}
    rename = (lambda n: f"{prefix}{n}" if n == "__START__" else n)
    for n, kind in g["nodes"].items():
        if kind == "workflow" and n in m["workflows"]:
            sn, se = flatten(m, n, prefix=f"{n}.")
            nodes.update(sn)
            edges += se
            outs = {a for a, _, _ in se}
            entry[n] = f"{n}.__START__"
            exits[n] = [x for x in sn if x not in outs]
        else:
            nodes[rename(n)] = kind
            entry[n], exits[n] = rename(n), [rename(n)]
    for a, b, c in g["edges"]:
        for x in exits[a]:
            edges.append((x, entry[b], c))
    return nodes, edges


def _descendants(edges: list) -> dict:
    out: dict = {}
    for a, b, _ in edges:
        out.setdefault(a, set()).add(b)
    memo: dict = {}

    def walk(n, seen=()):
        if n in memo:
            return memo[n]
        acc = set()
        for x in out.get(n, ()):
            if x not in seen:
                acc |= {x} | walk(x, seen + (n,))
        memo[n] = acc
        return acc
    for n in list(out):
        walk(n)
    return memo


def concurrent_agents(m: dict) -> set[frozenset]:
    """Pairs of agents that can run at the same time: neither follows the other, and they are not on
    alternative branches of a conditional route."""
    pairs = set()
    for wf in top_level_workflows(m):
        nodes, edges = flatten(m, wf)
        desc = _descendants(edges)
        exclusive = set()
        conds: dict = {}
        for a, b, c in edges:
            if c is not None:
                conds.setdefault(a, {}).setdefault(c, set()).update({b} | desc.get(b, set()))
        for branches in conds.values():
            sets = list(branches.values())
            for i, s in enumerate(sets):
                for t in sets[i + 1:]:
                    exclusive |= {frozenset((x, y)) for x in s for y in t}
        agents = [n for n, k in nodes.items() if k == "agent"]
        for i, a in enumerate(agents):
            for b in agents[i + 1:]:
                if b in desc.get(a, ()) or a in desc.get(b, ()) or frozenset((a, b)) in exclusive:
                    continue
                pairs.add(frozenset((a, b)))
    return pairs


def races(m: dict) -> list[dict]:
    """State keys written by two concurrent agents where at least one write is not partitioned."""
    out = []
    for pair in concurrent_agents(m):
        a, b = sorted(pair)
        A, B = m["agents"].get(a), m["agents"].get(b)
        if not A or not B:
            continue
        for k in sorted(set(A["writes"]) & set(B["writes"])):
            if not (k in A.get("partitioned_writes", []) and k in B.get("partitioned_writes", [])):
                out.append({"key": k, "agents": [a, b]})
    return sorted(out, key=lambda r: (r["key"], r["agents"]))


# ---------------------------------------------------------------- applying a proposal
class ProposalError(ValueError):
    pass


def _tool_ids_by_name(m: dict) -> dict:
    by: dict = {}
    for tid, t in m["tools"].items():
        by.setdefault(t["name"], []).append(tid)
    return by


def _owner(m: dict, module: str) -> str | None:
    return next((n for n, u in m["ldus"].items() if module in u.get("tool_modules", [])), None)


def _insert(m: dict, name: str, place: dict, problems: list) -> None:
    wf = place.get("workflow", "preparation")
    g = m["workflows"].get(wf)
    if g is None:
        problems.append(f"agent {name}: unknown workflow {wf}")
        return
    anchor = place.get("after") or place.get("parallel_with")
    if anchor not in g["nodes"]:
        problems.append(f"agent {name}: no node {anchor!r} in workflow {wf}")
        return
    g["nodes"][name] = "agent"
    if place.get("after"):
        outs = [e for e in g["edges"] if e[0] == anchor]
        g["edges"] = [e for e in g["edges"] if e[0] != anchor] + [[anchor, name, None]] + \
            [[name, b, c] for _, b, c in outs]
    else:
        ins = [[a, name, c] for a, b, c in g["edges"] if b == anchor]
        outs = [[name, b, c] for a, b, c in g["edges"] if a == anchor]
        g["edges"] += ins + outs


def apply(base: dict, prop: dict, items: list | None = None) -> tuple[dict, list, list]:
    """(map with the proposal applied, conflicts found while applying, change list). When `items` is
    given, every conflict also appends the items it involves as {kind, name} (design D4)."""
    m = copy.deepcopy(base)
    problems, changes = [], []
    items = [] if items is None else items
    mark = (lambda *ks: items.extend({"kind": k, "name": n} for k, n in ks))
    for cap in prop.get("capabilities") or []:
        if cap["id"] in m["capabilities"]:
            problems.append(f"capability {cap['id']} already exists")
            mark(("capability", cap["id"]))
        m["capabilities"][cap["id"]] = {"name": cap.get("name", ""), "domain": cap.get("domain", "")}
        changes.append({"kind": "capability", "name": cap["id"], "change": "added"})

    for u in prop.get("ldus") or []:
        exists = u["name"] in m["ldus"]
        if exists and not u.get("change"):
            problems.append(f"LDU name {u['name']} is already in use")
            mark(("ldu", u["name"]))
        cur = m["ldus"].get(u["name"], {"kind": u.get("kind"), "status": "active", "capabilities": [], "agents": [],
                                         "components": [], "tool_modules": [], "shared_tools": [], "parallel": []})
        for f in ("kind", "status"):
            if f in u:
                cur[f] = u[f]
        for f in ("capabilities", "components", "tool_modules", "shared_tools"):
            cur[f] = sorted(set(cur.get(f, [])) | set(u.get(f) or []))
        m["ldus"][u["name"]] = cur
        changes.append({"kind": "ldu", "name": u["name"], "change": "changed" if exists else "added",
                        "ldu_kind": cur["kind"]})

    names = _tool_ids_by_name(m)
    for t in prop.get("tools") or []:
        tid = f"{t['module']}.{t['name']}"
        if t["name"] in names and not t.get("change"):
            problems.append(f"tool name {t['name']} is already in use ({', '.join(names[t['name']])})")
            mark(("tool", tid), *(("tool", i) for i in names[t["name"]]))
        writes = sorted(t.get("writes") or [])
        m["tools"][tid] = {"name": t["name"], "module": t["module"], "owner_ldu": _owner(m, t["module"]),
                           "used_by": [], "reads": sorted(t.get("reads") or []), "writes": writes,
                           "partitioned_writes": writes if t.get("partitioned") else [],
                           "dynamic": False, "reads_all": False}
        changes.append({"kind": "tool", "name": tid, "change": "added",
                        "new_module": not any(x["module"] == t["module"] for x in base["tools"].values())})
    names = _tool_ids_by_name(m)

    for a in prop.get("agents") or []:
        name, ldu = a["name"], a.get("ldu")
        exists = name in m["agents"]
        if exists and not a.get("change"):
            problems.append(f"agent name {name} is already in use")
            mark(("agent", name))
        if ldu not in m["ldus"]:
            problems.append(f"agent {name}: unknown LDU {ldu}")
            mark(("agent", name))
            continue
        U = m["ldus"][ldu]
        if U["kind"] != "agent":
            problems.append(f"agent {name}: LDU {ldu} is of kind {U['kind']}, not agent")
            mark(("agent", name), ("ldu", ldu))
        U["capabilities"] = sorted(set(U["capabilities"]) | set(a.get("capabilities") or []))
        if name not in U["agents"]:
            U["agents"].append(name)
        if a.get("parallel") and name not in U["parallel"]:
            U["parallel"].append(name)
        tool_ids = []
        for tn in a.get("tools") or []:
            ids = names.get(tn)
            if not ids:
                problems.append(f"agent {name}: unknown tool {tn} (declare it under tools:)")
                mark(("agent", name))
                continue
            tid = ids[0] if len(ids) == 1 else next((i for i in ids if m["tools"][i]["owner_ldu"] == ldu), ids[0])
            tool_ids.append(tid)
            m["tools"][tid]["used_by"] = sorted(set(m["tools"][tid]["used_by"]) | {name})
        writes = set(a.get("writes") or []) | {k for t in tool_ids for k in m["tools"][t]["writes"]}
        pw = ({k for t in tool_ids for k in m["tools"][t]["partitioned_writes"]} |
              set(a.get("partitioned_writes") or [])) if a.get("parallel") else set()
        prev = m["agents"].get(name, {})
        m["agents"][name] = {**prev, "ldu": ldu, "skill": a.get("skill", prev.get("skill")),
                             "section": prev.get("section"), "tool_group": prev.get("tool_group", name),
                             "tools": sorted(set(prev.get("tools", [])) | set(tool_ids)),
                             "reads": sorted(set(prev.get("reads", [])) | set(a.get("reads") or [])),
                             "writes": sorted(set(prev.get("writes", [])) | writes),
                             "partitioned_writes": sorted(set(prev.get("partitioned_writes", [])) | pw),
                             "output_key": f"{name}_summary", "parallel": bool(a.get("parallel"))}
        if a.get("place"):
            before = len(problems)
            _insert(m, name, a["place"], problems)
            if len(problems) > before:
                mark(("agent", name))
        changes.append({"kind": "agent", "name": name, "change": "changed" if exists else "added",
                        "workflow": (a.get("place") or {}).get("workflow", "preparation") if a.get("place") else None})

    for h in prop.get("human_actions") or []:
        if h["name"] in m["human_actions"]:
            problems.append(f"human action {h['name']} already exists")
            mark(("human_action", h["name"]))
        unknown = [r for r in h.get("roles") or [] if r not in m["roles"]]
        if unknown:
            problems.append(f"human action {h['name']}: unknown roles {', '.join(unknown)}")
            mark(("human_action", h["name"]))
        m["human_actions"][h["name"]] = {"roles": list(h.get("roles") or []), "pack_edit": bool(h.get("pack_edit"))}
        changes.append({"kind": "human_action", "name": h["name"], "change": "added"})
    for p in prop.get("policy") or []:
        if p in m["policy"]:
            problems.append(f"policy parameter {p} already exists")
            mark(("policy", p))
        m["policy"][p] = {"configured": False}
        changes.append({"kind": "policy", "name": p, "change": "added"})
    return m, problems, changes


# ---------------------------------------------------------------- diff (no proposal)
SECTIONS = {"agents": "agent", "ldus": "ldu", "tools": "tool", "human_actions": "human_action",
            "policy": "policy", "capabilities": "capability"}


def diff(old: dict, new: dict) -> list[dict]:
    out = []
    for sec, kind in SECTIONS.items():
        a, b = old.get(sec, {}), new.get(sec, {})
        for n in sorted(set(a) | set(b)):
            if n not in a:
                c = {"kind": kind, "name": n, "change": "added"}
                if kind == "tool":
                    c["new_module"] = not any(t["module"] == b[n]["module"] for t in a.values())
                if kind == "ldu":
                    c["ldu_kind"] = b[n]["kind"]
                out.append(c)
            elif n not in b:
                out.append({"kind": kind, "name": n, "change": "removed"})
            elif a[n] != b[n]:
                out.append({"kind": kind, "name": n, "change": "changed",
                            "fields": sorted(f for f in set(a[n]) | set(b[n]) if a[n].get(f) != b[n].get(f))})
    for w in sorted(set(old.get("workflows", {})) | set(new.get("workflows", {}))):
        if old.get("workflows", {}).get(w) != new.get("workflows", {}).get(w):
            out.append({"kind": "workflow", "name": w, "change": "changed"})
    if old.get("gate") != new.get("gate"):
        out.append({"kind": "gate", "name": "gate", "change": "changed"})
    oe = {(e["method"], e["path"]) for e in old.get("endpoints", [])}
    ne = {(e["method"], e["path"]) for e in new.get("endpoints", [])}
    out += [{"kind": "endpoint", "name": f"{m} {p}", "change": "added"} for m, p in sorted(ne - oe)]
    out += [{"kind": "endpoint", "name": f"{m} {p}", "change": "removed"} for m, p in sorted(oe - ne)]
    return out


# ---------------------------------------------------------------- checks
def structural_conflicts(m: dict, items: list | None = None) -> list[str]:
    """Conflicts in the map as a whole. When `items` is given, also appends the items each conflict
    involves as {kind, name}, so the view can colour them (design D4)."""
    out = []
    items = [] if items is None else items
    mark = (lambda *ks: items.extend({"kind": k, "name": n} for k, n in ks))
    caps = m["capabilities"]
    served = set()
    owner: dict = {}
    for n, u in m["ldus"].items():
        for cap in u.get("capabilities", []):
            served.add(cap)
            if cap not in caps:
                out.append(f"LDU {n} names unknown capability {cap}")
                mark(("ldu", n), ("capability", cap))
        for a in u.get("agents", []):
            if a in owner:
                out.append(f"agent {a} is in more than one LDU: {owner[a]}, {n}")
                mark(("agent", a), ("ldu", owner[a]), ("ldu", n))
            owner[a] = n
    for cap in sorted(set(caps) - served):
        out.append(f"capability {cap} is not served by any LDU")
        mark(("capability", cap))
    names = naming_problems(m["ldus"])
    if names:
        out += names
        all_agents = {a for u in m["ldus"].values() for a in u.get("agents", [])}
        for n, u in m["ldus"].items():
            if not LDU_NAME.match(n) or "agent" in n or n in all_agents:
                mark(("ldu", n))
            for a in u.get("agents", []):
                if not AGENT_NAME.match(a):
                    mark(("agent", a))
            for c in u.get("capabilities", []):
                if not CAPABILITY_ID.match(c):
                    mark(("ldu", n), ("capability", c))
    for c in sorted(caps):
        if not CAPABILITY_ID.match(c):
            out.append(f"capability {c}: not of the form CAP-nn")
            mark(("capability", c))
    for tid, t in sorted(m["tools"].items()):
        if not t.get("owner_ldu") and not _owner(m, t["module"]):
            out.append(f"tool {tid} has no owning LDU (add module {t['module']} to an LDU's tool_modules)")
            mark(("tool", tid))
    for r in races(m):
        out.append(f"state key {r['key']} is written by concurrent agents {r['agents'][0]} and {r['agents'][1]} "
                   f"without partitioning")
        mark(("agent", r["agents"][0]), ("agent", r["agents"][1]), ("state_key", r["key"]))
    return out


def overlaps(base: dict, m: dict, changes: list) -> tuple[list, list]:
    out, warnings = [], []
    concurrent = concurrent_agents(m)
    for c in changes:
        if c["kind"] == "agent" and c["change"] != "removed" and c["name"] in m["agents"]:
            a = m["agents"][c["name"]]
            for k in a["writes"]:
                others = sorted(n for n, x in m["agents"].items() if n != c["name"] and k in x["writes"]
                                and frozenset((n, c["name"])) not in concurrent)
                if others:
                    out.append(f"agent {c['name']} writes {k}, also written by {', '.join(others)}")
            caps = set(m["ldus"][a["ldu"]]["capabilities"])
            for n, u in sorted(m["ldus"].items()):
                shared = sorted(caps & set(u["capabilities"]))
                if n != a["ldu"] and shared:
                    out.append(f"agent {c['name']} (LDU {a['ldu']}) shares capability {', '.join(shared)} with LDU {n}")
            for tid in a["tools"]:
                if m["tools"][tid].get("dynamic"):
                    warnings.append(f"agent {c['name']} uses {tid}, whose state access is partly dynamic")
        if c["kind"] == "tool" and c["change"] == "added":
            t = m["tools"][c["name"]]
            same = sorted(i for i, x in base["tools"].items() if x["name"] == t["name"] and i != c["name"])
            if same:
                out.append(f"tool {c['name']} has the same name as {', '.join(same)}")
    return sorted(set(out)), sorted(set(warnings))


def _reasons(prop: dict | None) -> dict:
    """(kind, name) -> the proposal's `reason:` for building a new item rather than reusing one."""
    out = {}
    for u in (prop or {}).get("ldus") or []:
        out[("ldu", u["name"])] = u.get("reason")
    for a in (prop or {}).get("agents") or []:
        out[("agent", a["name"])] = a.get("reason")
    for t in (prop or {}).get("tools") or []:
        out[("tool", f"{t['module']}.{t['name']}")] = t.get("reason")
    return out


def reuse(base: dict, m: dict, changes: list, prop: dict | None = None) -> tuple[list, list]:
    """(reuse suggestions, warnings): for each new LDU, agent or tool, what already exists in the base map
    that could serve instead (design D5). Advisory only: never a conflict. In proposal mode, a new item
    with candidates and no `reason:` is a warning (D6)."""
    out = []
    reasons = _reasons(prop)
    b_ldus, b_agents, b_tools = base.get("ldus", {}), base.get("agents", {}), base.get("tools", {})
    for c in changes:
        if c["change"] != "added":
            continue
        k, n = c["kind"], c["name"]
        if k == "ldu" and m["ldus"].get(n, {}).get("kind") == "agent":
            for cap in m["ldus"][n].get("capabilities", []):
                cands = sorted(x for x, u in b_ldus.items() if x != n and u.get("kind") == "agent"
                               and u.get("status") == "active" and cap in u.get("capabilities", []))
                if cands:
                    out.append({"kind": "ldu", "item": n, "why": f"already serves {cap}", "candidates": cands})
        if k == "agent" and n in m["agents"]:
            a = m["agents"][n]
            writes = set(a.get("writes", []))
            if writes:
                similar = sorted(x for x, o in b_agents.items()
                                 if x != n and len(writes & set(o.get("writes", []))) * 2 >= len(writes))
                if similar:
                    out.append({"kind": "agent", "item": n, "candidates": similar,
                                "why": "writes mostly the same state keys (extend instead?)"})
            for key in sorted(writes):
                cands = sorted(t for t, x in b_tools.items() if key in x.get("writes", []) and t not in a.get("tools", []))
                if cands:
                    out.append({"kind": "agent", "item": n, "why": f"tools that already write {key}",
                                "candidates": cands})
            skill = a.get("skill")
            if skill and not any(o.get("skill") == skill for x, o in b_agents.items() if x != n):
                caps = set(m["ldus"].get(a.get("ldu"), {}).get("capabilities", []))
                peers = sorted({f"{o['skill']} (tool group {o.get('tool_group')})" for x, o in b_agents.items()
                                if o.get("skill") and caps & set(b_ldus.get(o.get("ldu"), {}).get("capabilities", []))})
                if peers:
                    out.append({"kind": "agent", "item": n, "why": f"skill {skill} is new; skills already used for "
                                f"{', '.join(sorted(caps))}", "candidates": peers})
        if k == "tool" and n in m["tools"]:
            t = m["tools"][n]
            own = t.get("owner_ldu")
            for key in t.get("writes", []):
                cands = sorted((x for x, o in b_tools.items() if x != n and key in o.get("writes", [])),
                               key=lambda x: (b_tools[x].get("owner_ldu") != own, x))     # same LDU first
                if cands:
                    out.append({"kind": "tool", "item": n, "why": f"already write {key}", "candidates": cands})
    warnings = []
    for s in out:
        r = reasons.get((s["kind"], s["item"]))
        if r:
            s["reason"] = r
        elif prop is not None:
            w = f"{s['kind']} {s['item']} has reuse candidates and gives no reason"
            if w not in warnings:
                warnings.append(w)
    return out, warnings


def reuse_line(s: dict) -> str:
    line = f"{s['kind']} {s['item']}: {s['why']}: {', '.join(s['candidates'])}"
    return line + (f" (reason: {s['reason']})" if s.get("reason") else "")


def touch_points(m: dict, changes: list) -> list[str]:
    tp: list[str] = []

    def add(*items):
        tp.extend(i for i in items if i not in tp)
    gate_reads = set(m["gate"]["reads"])
    for c in changes:
        k, n = c["kind"], c["name"]
        if k == "agent" and c["change"] == "added":
            a = m["agents"][n]
            add(f"cpa_agents/ldu/manifest.yaml: add {n} to LDU {a['ldu']}",
                f"cpa_agents/mesh/agents.py: build() entry for {n}",
                f"cpa_agents/tools/__init__.py: BY_SPECIALIST group for {n}",
                f"cpa_agents/skills/{a.get('skill') or '<skill>'}/SKILL.md",
                f"cpa_agents/mesh/orchestrator.py: place {n} in workflow {c.get('workflow') or '<workflow>'}",
                "tests/test_mesh.py: scripted model for the new agent",
                "tests/test_ldu_manifest.py: agent count",
                f"{DOC}: section 2 and 3.4 diagrams, agent and tool reference")
        if k == "agent" and c["change"] == "changed" and "tools" in c.get("fields", ["tools"]):
            add(f"cpa_agents/tools/__init__.py: BY_SPECIALIST group for {n}",
                f"cpa_agents/skills/{m['agents'][n].get('skill') or '<skill>'}/SKILL.md: tool guidance",
                f"{DOC}: agent and tool reference")
        if k == "agent" and (gate_reads & set(m["agents"].get(n, {}).get("writes", []))):
            keys = ", ".join(sorted(gate_reads & set(m["agents"][n]["writes"])))
            add(f"cpa_agents/rules/gate.py: {n} writes {keys}, which the gate reads",
                "tests/test_gate_rules.py", f"{DOC}: section 7.3 gate")
        if k == "ldu" and c["change"] == "added":
            add(f"cpa_agents/ldu/manifest.yaml: LDU {n}", f"docker-compose.yml: service for {n}",
                "tests/test_ldu_manifest.py: active LDU count", f"{DOC}: section 5.1 deployment diagram")
        if k == "tool" and c["change"] == "added":
            mod = m["tools"][n]["module"]
            add(f"cpa_agents/tools/{mod}.py: implement {m['tools'][n]['name']}",
                "cpa_agents/tools/__init__.py: import and BY_SPECIALIST", "tests/test_tools.py",
                f"{DOC}: agent and tool reference")
            if c.get("new_module"):
                add(f"cpa_agents/ldu/manifest.yaml: tool_modules entry for {mod}")
        if k == "human_action":
            add(f"workbench/permissions.py: ACTIONS[{n!r}]", "workbench/gates.py: prerequisites and handler",
                "workbench/app.py: endpoint wiring", "workbench/frontend/src/components/tabs.tsx: action dialog",
                f"{DOC}: human steps and roles")
        if k == "policy":
            add(f"cpa_agents/policy.yaml: {n}", "tests/test_policy.py", f"{DOC}: section 7.4 policy")
        if k == "capability":
            add(f"AST.md: [{n}] heading")
        if k == "workflow":
            add(f"cpa_agents/mesh/orchestrator.py: workflow {n}", "tests/test_mesh.py: graph structure",
                f"{DOC}: section 2 and 3.4 diagrams")
        if k == "gate":
            add("tests/test_gate_rules.py", f"{DOC}: section 7.3 gate")
        if k == "endpoint":
            add(f"{DOC}: workbench endpoints")
    if changes:
        add("cpa_agents/ldu/architecture_map.json: regenerate with `python -m cpa_agents.ldu.archmap --write`")
    return tp


# ---------------------------------------------------------------- the map at a git ref (design D7)
class SinceError(RuntimeError):
    pass


def map_at(ref: str) -> dict:
    """The checked-in architecture map as it was at git `ref`, upgraded to the current field names."""
    import subprocess
    from .archmap import MAP_PATH

    def git(*args):
        try:
            p = subprocess.run(["git", *args], cwd=MAP_PATH.parent, capture_output=True, text=True,
                               encoding="utf-8", timeout=60)
        except (OSError, subprocess.SubprocessError) as e:
            raise SinceError(f"cannot run git: {e}") from e
        if p.returncode:
            raise SinceError(p.stderr.strip() or f"git {' '.join(args)} failed")
        return p.stdout
    top = Path(git("rev-parse", "--show-toplevel").strip())
    rel = MAP_PATH.resolve().relative_to(top.resolve()).as_posix()
    try:
        git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    except SinceError:
        raise SinceError(f"unknown git ref {ref!r}") from None
    try:
        text = git("show", f"{ref}:{rel}")
    except SinceError:
        raise SinceError(f"{rel} does not exist at {ref}: no architecture map was committed there") from None
    return upgrade_legacy(json.loads(text))


def upgrade_legacy(m: dict) -> dict:
    """Rename pre-`rename-capabilities-ldus-agents` fields and names (ast_units/DU-nn, `<x>-agent` LDUs,
    agents without `_agent`) so an old map compares with a current one. Only fields that hold agent or
    LDU names are renamed: tool groups, workflow names and tool modules keep their own names."""
    from .manifest import LEGACY_AGENT_NAMES, LEGACY_LDU_NAMES
    cap = (lambda c: "CAP-" + c[3:] if isinstance(c, str) and c.startswith("DU-") else c)
    ag = (lambda a: LEGACY_AGENT_NAMES.get(a, a))
    ldu = (lambda u: LEGACY_LDU_NAMES.get(u, u))
    m = copy.deepcopy(m)
    if "ast_units" in m:
        m["capabilities"] = m.pop("ast_units")
    m["capabilities"] = {cap(k): v for k, v in m.get("capabilities", {}).items()}
    ldus = {}
    for n, u in m.get("ldus", {}).items():
        if "ast_units" in u:
            u["capabilities"] = u.pop("ast_units")
        u["capabilities"] = [cap(c) for c in u.get("capabilities", [])]
        u["agents"] = [ag(a) for a in u.get("agents", [])]
        u["parallel"] = [ag(a) for a in u.get("parallel", [])]
        ldus[ldu(n)] = u
    m["ldus"] = ldus
    agents = {}
    for n, a in m.get("agents", {}).items():
        a["ldu"] = ldu(a.get("ldu"))
        if a.get("output_key") == f"{n}_summary":
            a["output_key"] = f"{ag(n)}_summary"
        agents[ag(n)] = a
    m["agents"] = agents
    for t in m.get("tools", {}).values():
        t["used_by"] = sorted(ag(a) for a in t.get("used_by", []))
        t["owner_ldu"] = ldu(t.get("owner_ldu")) if t.get("owner_ldu") else t.get("owner_ldu")
    for g in m.get("workflows", {}).values():
        agent_nodes = {n for n, k in g.get("nodes", {}).items() if k == "agent"}
        g["nodes"] = {(ag(n) if n in agent_nodes else n): k for n, k in g.get("nodes", {}).items()}
        g["edges"] = [[ag(a) if a in agent_nodes else a, ag(b) if b in agent_nodes else b, c]
                      for a, b, c in g.get("edges", [])]
    for s in m.get("state_keys", {}).values():
        for f in ("written_by_agents", "read_by_agents"):
            if f in s:
                s[f] = sorted(ag(a) for a in s[f])
    return m


# ---------------------------------------------------------------- report
def report(base: dict, prop: dict | None = None, current: dict | None = None) -> dict:
    """Proposal mode (prop given) or diff mode (current = map generated from the working tree)."""
    r, _ = report_with_map(base, prop, current)
    return r


def report_with_map(base: dict, prop: dict | None = None, current: dict | None = None) -> tuple[dict, dict]:
    """(report, the map it describes: base with the proposal applied, or the working-tree map)."""
    items: list = []
    if prop is not None:
        m, conflicts, changes = apply(base, prop, items)
    else:
        m, conflicts, changes = current, [], diff(base, current)
    conflicts = conflicts + structural_conflicts(m, items)
    ov, warnings = overlaps(base, m, changes)
    ru, ru_warnings = reuse(base, m, changes, prop)
    seen, conflict_items = set(), []
    for i in items:
        if (i["kind"], i["name"]) not in seen:
            seen.add((i["kind"], i["name"]))
            conflict_items.append(i)
    return ({"changes": changes, "conflicts": conflicts, "overlaps": ov, "reuse": ru,
             "warnings": warnings + ru_warnings, "touch_points": touch_points(m, changes),
             "conflict_items": sorted(conflict_items, key=lambda i: (i["kind"], i["name"]))}, m)


def render(r: dict) -> str:
    lines = []
    for title, key in (("Conflicts", "conflicts"), ("Overlaps", "overlaps"), ("Reuse", "reuse"),
                       ("Warnings", "warnings"), ("Touch points", "touch_points")):
        items = [reuse_line(x) for x in r.get(key, [])] if key == "reuse" else r[key]
        lines.append(f"{title} ({len(items)})")
        lines += [f"  - {x}" for x in items] or ["  none"]
    lines.insert(0, "Changes (%d)" % len(r["changes"]))
    for i, c in enumerate(r["changes"], 1):
        lines.insert(i, f"  - {c['change']} {c['kind']} {c['name']}")
    return "\n".join(lines)


def main(argv=None) -> int:
    from .archmap import generate, load_checked_in
    p = argparse.ArgumentParser(description="Impact of a proposed agent, LDU or tool on the architecture map.",
                                epilog="Proposal format:\n" + PROPOSAL_HELP,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("proposal", nargs="?", help="proposal YAML; omit to compare the working tree with the map")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--since", metavar="REF",
                   help="compare the working tree with the map as committed at this git ref (e.g. main), "
                        "so changes show even after the map was regenerated; not with a proposal")
    p.add_argument("--html", metavar="PATH",
                   help="also write the architecture view with this report drawn on top (added green, changed "
                        "amber, conflicts red)")
    args = p.parse_args(argv)
    if args.since and args.proposal:
        p.error("--since compares the working tree with a ref; it cannot be combined with a proposal")
    if args.since:
        try:
            base = map_at(args.since)
        except SinceError as e:
            print(f"impact: {e}", file=sys.stderr)
            return 2
    else:
        base = load_checked_in()
    if args.proposal:
        r, m = report_with_map(base, prop=yaml.safe_load(Path(args.proposal).read_text(encoding="utf-8")) or {})
        title = f"CPA architecture with proposal {Path(args.proposal).name}"
    else:
        r, m = report_with_map(base, current=json.loads(json.dumps(generate())))
        title = (f"CPA architecture: working tree against {args.since}" if args.since
                 else "CPA architecture: working tree against the checked-in map")
    print(json.dumps(r, indent=1) if args.json else render(r))
    if args.html:
        from .archview import render as render_html
        out = Path(args.html)
        out.write_text(render_html(m, overlay=r, base=base, title=title), encoding="utf-8", newline="\n")
        print(f"wrote {out.resolve()}", file=sys.stderr if args.json else sys.stdout)
    return 1 if r["conflicts"] else 0


if __name__ == "__main__":
    sys.exit(main())

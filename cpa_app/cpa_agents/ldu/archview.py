"""Architecture view (architecture-map spec: "Architecture view"; design D1, D3, D4): the architecture
map as one self-contained HTML page. Capabilities, LDUs and agents in linked columns, a detail pane
for every agent, LDU, tool, capability and state key, and every workflow drawn as an SVG graph.

The page is built only from a map dict, so it shows what the map shows. It loads nothing from
anywhere else: inline CSS, inline SVG and a few lines of inline script for selection.

    python -m cpa_agents.ldu.archmap --html [PATH]              the current map
    python -m cpa_agents.ldu.impact [proposal] --html PATH      with the impact report drawn on top

With an overlay (an impact report), added items are green, changed amber, removed struck through and
items named in a conflict red, and the report is shown at the top."""
from html import escape

STATUS_ORDER = ("conflict", "added", "changed", "removed")      # first match wins
KIND_PREFIX = {"capability": "cap", "ldu": "ldu", "agent": "agent", "tool": "tool", "state_key": "key"}


def _id(kind: str, name: str) -> str:
    return f"{KIND_PREFIX[kind]}:{name}"


def _e(s) -> str:
    return escape(str(s), quote=True)


# ---------------------------------------------------------------- workflow layout
def layers(g: dict) -> dict:
    """Layer of every node: its longest path from __START__ (parallel branches share a layer)."""
    nodes = list(g["nodes"])
    preds: dict = {n: [] for n in nodes}
    for a, b, _ in g["edges"]:
        preds.setdefault(b, []).append(a)
        preds.setdefault(a, [])
    memo: dict = {}

    def depth(n, seen=()):
        if n in memo:
            return memo[n]
        ps = [p for p in preds.get(n, []) if p not in seen and p != n]
        memo[n] = 0 if not ps else 1 + max(depth(p, seen + (n,)) for p in ps)
        return memo[n]
    return {n: depth(n) for n in preds}


NODE_H, ROW_GAP, COL_GAP, CHAR_W, PAD = 30, 56, 22, 7.2, 14


def _label(name: str) -> str:
    return "start" if name == "__START__" else name


def workflow_svg(name: str, g: dict, status_of=lambda kind, n: "", workflows=()) -> str:
    lay = layers(g)
    rows: dict = {}
    for n in g["nodes"]:                                     # graph order within a layer
        rows.setdefault(lay.get(n, 0), []).append(n)
    width = {n: max(60, int(len(_label(n)) * CHAR_W) + 2 * PAD) for n in g["nodes"]}
    row_w = {r: sum(width[n] for n in ns) + COL_GAP * (len(ns) - 1) for r, ns in rows.items()}
    total_w = max(row_w.values(), default=200) + 40
    pos: dict = {}
    for r, ns in sorted(rows.items()):
        x = (total_w - row_w[r]) / 2
        for n in ns:
            pos[n] = (x, 20 + r * (NODE_H + ROW_GAP))
            x += width[n] + COL_GAP
    total_h = 20 + (max(rows, default=0) + 1) * (NODE_H + ROW_GAP)

    out = [f'<svg class="wf" id="wf-{_e(name)}" xmlns="http://www.w3.org/2000/svg" width="{total_w:.0f}" '
           f'height="{total_h:.0f}" viewBox="0 0 {total_w:.0f} {total_h:.0f}" role="img" '
           f'aria-label="workflow {_e(name)}">']
    labels = []
    for a, b, cond in g["edges"]:
        if a not in pos or b not in pos:
            continue
        (xa, ya), (xb, yb) = pos[a], pos[b]
        x1, y1 = xa + width[a] / 2, ya + NODE_H
        x2, y2 = xb + width[b] / 2, yb
        if yb <= ya:                                         # back edge: round the right-hand side
            x1, y1, x2, y2 = xa + width[a], ya + NODE_H / 2, xb + width[b], yb + NODE_H / 2
            cx = max(x1, x2) + 40
            d = f"M{x1:.0f},{y1:.0f} C{cx:.0f},{y1:.0f} {cx:.0f},{y2:.0f} {x2:.0f},{y2:.0f}"
        else:
            my = (y1 + y2) / 2
            d = f"M{x1:.0f},{y1:.0f} C{x1:.0f},{my:.0f} {x2:.0f},{my:.0f} {x2:.0f},{y2:.0f}"
        cond_attr = f' data-cond="{_e(cond)}"' if cond else ""
        out.append(f'<path class="edge" d="{d}" data-from="{_e(a)}" data-to="{_e(b)}"{cond_attr} '
                   f'marker-end="url(#arrow)"/>')
        if cond:
            lx, ly = (x1 + x2) / 2, (y1 + y2) / 2
            w = len(cond) * CHAR_W + 10
            labels.append(f'<g class="cond"><rect x="{lx - w / 2:.0f}" y="{ly - 9:.0f}" width="{w:.0f}" height="18" '
                          f'rx="4"/><text x="{lx:.0f}" y="{ly + 4:.0f}">{_e(cond)}</text></g>')
    out += labels
    for n, kind in g["nodes"].items():
        x, y = pos[n]
        st = status_of("agent", n) if kind == "agent" else ""
        attrs = f'class="node k-{_e(kind)} {st}" data-layer="{lay.get(n, 0)}" data-node="{_e(n)}"'
        if kind == "agent":
            attrs += f' data-target="{_e(_id("agent", n))}" tabindex="0"'
        elif kind == "workflow" and n in workflows:
            attrs += f' data-wf="wf-{_e(n)}" tabindex="0"'
        rx = 15 if kind in ("start", "join") else 5
        out.append(f'<g {attrs}><rect x="{x:.0f}" y="{y:.0f}" width="{width[n]}" height="{NODE_H}" rx="{rx}"/>'
                   f'<text x="{x + width[n] / 2:.0f}" y="{y + NODE_H / 2 + 4:.0f}">{_e(_label(n))}</text></g>')
    out.append("</svg>")
    return "".join(out)


# ---------------------------------------------------------------- derived data
def state_keys(m: dict) -> dict:
    """Readers and writers of every state key, from the agents and tools (so a proposal's new keys show)."""
    sk: dict = {}

    def k(key):
        return sk.setdefault(key, {"written_by_agents": set(), "read_by_agents": set(), "written_by_tools": set(),
                                   "read_by_tools": set(), "read_by_gate": False})
    for tid, t in m.get("tools", {}).items():
        for key in t.get("writes", []):
            k(key)["written_by_tools"].add(tid)
        for key in t.get("reads", []):
            k(key)["read_by_tools"].add(tid)
    for n, a in m.get("agents", {}).items():
        for key in a.get("writes", []):
            k(key)["written_by_agents"].add(n)
        for key in a.get("reads", []):
            k(key)["read_by_agents"].add(n)
    for key in m.get("gate", {}).get("reads", []):
        k(key)["read_by_gate"] = True
    return {key: {f: (sorted(v) if isinstance(v, set) else v) for f, v in d.items()} for key, d in sorted(sk.items())}


def agent_workflows(m: dict) -> dict:
    out: dict = {}
    for w, g in sorted(m.get("workflows", {}).items()):
        for n, kind in g["nodes"].items():
            if kind == "agent":
                out.setdefault(n, []).append(w)
    return out


def _nested_in(m: dict) -> dict:
    return {n: w for w, g in m.get("workflows", {}).items() for n, k in g["nodes"].items() if k == "workflow"}


# ---------------------------------------------------------------- overlay
def _status_fn(overlay: dict | None):
    if not overlay:
        return lambda kind, name: ""
    st: dict = {}
    for c in overlay.get("changes", []):
        st.setdefault((c["kind"], c["name"]), set()).add(c["change"])
    for c in overlay.get("conflict_items", []):
        st.setdefault((c["kind"], c["name"]), set()).add("conflict")

    def status(kind, name):
        s = st.get((kind, name), set())
        return next((x for x in STATUS_ORDER if x in s), "")
    return status


def _with_removed(m: dict, base: dict | None, overlay: dict | None) -> dict:
    """The map plus items the overlay reports removed (taken from the base map), so they can be shown."""
    if not (base and overlay):
        return m
    sec = {"agent": "agents", "ldu": "ldus", "tool": "tools", "capability": "capabilities"}
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in m.items()}
    for c in overlay.get("changes", []):
        s = sec.get(c["kind"])
        if c["change"] == "removed" and s and c["name"] in base.get(s, {}):
            out[s][c["name"]] = base[s][c["name"]]
    return out


# ---------------------------------------------------------------- page parts
def _list(items, kind=None) -> str:
    if not items:
        return '<span class="none">none</span>'
    if kind is None:
        return ", ".join(f"<code>{_e(i)}</code>" for i in items)
    return ", ".join(f'<a href="#" data-target="{_e(_id(kind, i))}"><code>{_e(i)}</code></a>' for i in items)


def _dl(rows: list) -> str:
    return "<dl>" + "".join(f"<dt>{_e(k)}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"


def _item(kind: str, name: str, label: str, sub: str, links: set, status: str, extra_cls: str = "") -> str:
    return (f'<a href="#" class="item {kind} {status} {extra_cls}" id="{_e(_id(kind, name))}" '
            f'data-target="{_e(_id(kind, name))}" data-links="{_e(" ".join(sorted(links)))}">'
            f'<span class="name">{_e(label)}</span>'
            + (f'<span class="sub">{sub}</span>' if sub else "") + "</a>")


def _report_panel(r: dict) -> str:
    from .impact import reuse_line
    parts = []
    sections = (("Changes", [f"{c['change']} {c['kind']} {c['name']}" for c in r.get("changes", [])]),
                ("Conflicts", r.get("conflicts", [])), ("Overlaps", r.get("overlaps", [])),
                ("Reuse", [reuse_line(x) for x in r.get("reuse", [])]),
                ("Warnings", r.get("warnings", [])), ("Touch points", r.get("touch_points", [])))
    for title, items in sections:
        cls = " bad" if title == "Conflicts" and items else ""
        body = "".join(f"<li>{_e(i)}</li>" for i in items) or '<li class="none">none</li>'
        parts.append(f'<details class="rep{cls}"{" open" if items and title != "Touch points" else ""}>'
                     f"<summary>{title} ({len(items)})</summary><ul>{body}</ul></details>")
    return '<section id="report"><h2>Impact report</h2>' + "".join(parts) + "</section>"


LEGEND = ('<div class="legend"><span class="item added">added</span><span class="item changed">changed</span>'
          '<span class="item removed">removed</span><span class="item conflict">in a conflict</span></div>')


def render(m: dict, overlay: dict | None = None, base: dict | None = None, title: str = "CPA architecture") -> str:
    """The page for map `m`. `overlay` is an impact report (changes, conflicts, ..., conflict_items);
    `base` is the map before the change, used to show removed items."""
    m = _with_removed(m, base, overlay)
    status = _status_fn(overlay)
    caps, ldus, agents, tools = m.get("capabilities", {}), m.get("ldus", {}), m.get("agents", {}), m.get("tools", {})
    keys = state_keys(m)
    in_wf = agent_workflows(m)
    nested = _nested_in(m)

    # links: everything connected to an item, across the three columns
    cap_ldus = {c: {n for n, u in ldus.items() if c in u.get("capabilities", [])} for c in caps}
    links: dict = {}
    for c in caps:
        links[_id("capability", c)] = {_id("ldu", n) for n in cap_ldus[c]} | \
            {_id("agent", a) for n in cap_ldus[c] for a in ldus[n].get("agents", [])}
    for n, u in ldus.items():
        links[_id("ldu", n)] = {_id("capability", c) for c in u.get("capabilities", [])} | \
            {_id("agent", a) for a in u.get("agents", [])}
    for a, x in agents.items():
        u = ldus.get(x.get("ldu"), {})
        links[_id("agent", a)] = {_id("ldu", x.get("ldu"))} | {_id("capability", c) for c in u.get("capabilities", [])}

    # ---- columns ----
    col_caps = [_item("capability", c, c, f"{_e(v.get('name', ''))}<br><small>{_e(v.get('domain', ''))}</small>",
                      links[_id("capability", c)], status("capability", c)) for c, v in sorted(caps.items())]
    active = sorted((n for n, u in ldus.items() if u.get("status") != "planned"),
                    key=lambda n: (ldus[n].get("kind") != "agent", n))
    planned = sorted(n for n, u in ldus.items() if u.get("status") == "planned")

    def ldu_item(n):
        u = ldus[n]
        sub = f"{_e(u.get('kind'))}" + (f" · {len(u['agents'])} agent{'s' if len(u['agents']) != 1 else ''}" if u.get("agents") else "") + \
            (" · planned" if u.get("status") == "planned" else "")
        return _item("ldu", n, n, sub, links[_id("ldu", n)], status("ldu", n),
                     "planned" if u.get("status") == "planned" else "")
    col_ldus = [ldu_item(n) for n in active]
    if planned:
        col_ldus.append('<h4 class="grp">Planned</h4>')
        col_ldus += [ldu_item(n) for n in planned]
    col_agents = []
    for n in active + planned:
        hosted = [a for a in ldus[n].get("agents", []) if a in agents]
        if not hosted:
            continue
        col_agents.append(f'<h4 class="grp">{_e(n)}</h4>')
        col_agents += [_item("agent", a, a, _e(agents[a].get("skill") or ""), links[_id("agent", a)],
                             status("agent", a)) for a in sorted(hosted)]
    orphans = sorted(a for a in agents if agents[a].get("ldu") not in ldus)
    if orphans:
        col_agents.append('<h4 class="grp">No LDU</h4>')
        col_agents += [_item("agent", a, a, "", links.get(_id("agent", a), set()), status("agent", a))
                       for a in orphans]

    # ---- detail pane ----
    details = []

    def detail(kind, name, heading, rows):
        details.append(f'<div class="detail {status(kind, name)}" id="d-{_e(_id(kind, name))}" hidden>'
                       f'<h3><small>{_e(kind.replace("_", " "))}</small> {_e(heading)}</h3>{_dl(rows)}</div>')
    for c, v in caps.items():
        detail("capability", c, c, [("name", _e(v.get("name", ""))), ("domain", _e(v.get("domain", ""))),
                                    ("served by", _list(sorted(cap_ldus[c]), "ldu"))])
    for n, u in ldus.items():
        detail("ldu", n, n, [("kind", _e(u.get("kind"))), ("status", _e(u.get("status"))),
                             ("capabilities", _list(u.get("capabilities", []), "capability")),
                             ("agents", _list(u.get("agents", []), "agent")),
                             ("parallel agents", _list(u.get("parallel", []), "agent")),
                             ("components", _list(u.get("components", []))),
                             ("tool modules", _list(u.get("tool_modules", []))),
                             ("shared tools", _list(u.get("shared_tools", []))),
                             ("concurrency", _e(u.get("concurrency", "default"))),
                             ("max attempts", _e(u.get("max_attempts", "default"))),
                             ("model", _e(u.get("model") or "default (CPA_MODEL)"))])
    for a, x in agents.items():
        tool_rows = ", ".join(f'<a href="#" data-target="{_e(_id("tool", t))}"><code>{_e(t)}</code></a>'
                              f'<small> ({_e(tools.get(t, {}).get("owner_ldu") or "no owner")})</small>'
                              for t in x.get("tools", [])) or '<span class="none">none</span>'
        detail("agent", a, a, [("LDU", _list([x.get("ldu")], "ldu")), ("skill", _list([x.get("skill")] if x.get("skill") else [])),
                               ("tool group", _list([x.get("tool_group")] if x.get("tool_group") else [])),
                               ("section", _list([x.get("section")] if x.get("section") else [])),
                               ("tools", tool_rows), ("reads", _list(x.get("reads", []), "state_key")),
                               ("writes", _list(x.get("writes", []), "state_key")),
                               ("partitioned writes", _list(x.get("partitioned_writes", []), "state_key")),
                               ("runs in parallel", "yes" if x.get("parallel") else "no"),
                               ("workflows", ", ".join(f'<a href="#wf-{_e(w)}"><code>{_e(w)}</code></a>'
                                                       for w in in_wf.get(a, [])) or '<span class="none">none</span>'),
                               ("output key", _list([x.get("output_key")] if x.get("output_key") else []))])
    for t, x in tools.items():
        detail("tool", t, t, [("module", _list([x.get("module")])), ("owner LDU", _list([x["owner_ldu"]], "ldu")
                                                                       if x.get("owner_ldu") else "none"),
                              ("used by", _list(x.get("used_by", []), "agent")),
                              ("reads", _list(x.get("reads", []), "state_key")),
                              ("writes", _list(x.get("writes", []), "state_key")),
                              ("partitioned writes", _list(x.get("partitioned_writes", []), "state_key")),
                              ("state access partly dynamic", "yes" if x.get("dynamic") else "no")])
    for k, x in keys.items():
        detail("state_key", k, k, [("written by agents", _list(x["written_by_agents"], "agent")),
                                   ("read by agents", _list(x["read_by_agents"], "agent")),
                                   ("written by tools", _list(x["written_by_tools"], "tool")),
                                   ("read by tools", _list(x["read_by_tools"], "tool")),
                                   ("read by the gate", "yes" if x["read_by_gate"] else "no")])

    # ---- workflows ----
    wfs = m.get("workflows", {})
    order = sorted(wfs, key=lambda w: (w in nested, -len(wfs[w]["nodes"]), w))     # main flows first
    wf_html = "".join(
        f'<figure><figcaption><code>{_e(w)}</code>'
        + (f' <small>(nested in <a href="#wf-{_e(nested[w])}">{_e(nested[w])}</a>)</small>' if w in nested else "")
        + f"</figcaption>{workflow_svg(w, wfs[w], status, workflows=wfs)}</figure>" for w in order)

    counts = (f"{len(caps)} capabilities · {len([n for n in ldus if n in active])} active LDUs, {len(planned)} planned · "
              f"{len(agents)} agents · {len(tools)} tools · {len(keys)} state keys · {len(wfs)} workflows")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(title)}</title><style>{CSS}</style></head>
<body>
<header><h1>{_e(title)}</h1><p class="about">{_e(m.get("about", ""))}</p><p class="counts">{counts}</p>
{LEGEND if overlay else ""}</header>
{_report_panel(overlay) if overlay else ""}
<div class="layout">
<main class="cols">
<section class="col" id="col-capabilities"><h2>Capabilities</h2>{"".join(col_caps)}</section>
<section class="col" id="col-ldus"><h2>LDUs</h2>{"".join(col_ldus)}</section>
<section class="col" id="col-agents"><h2>Agents</h2>{"".join(col_agents)}</section>
</main>
<aside id="detail"><p class="hint">Select a capability, LDU or agent to see what it connects to.</p>
{"".join(details)}</aside>
</div>
<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs><marker id="arrow" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0L10,5L0,10z" fill="#8c959f"/></marker></defs></svg>
<section id="workflows"><h2>Workflows</h2>{wf_html}</section>
<script>{JS}</script>
</body></html>
"""


CSS = """
:root{--fg:#1f2328;--mut:#656d76;--bd:#d0d7de;--bg:#fff;--sel:#0969da;--rel:#ddf4ff;
--add:#dafbe1;--add-b:#1a7f37;--chg:#fff8c5;--chg-b:#9a6700;--bad:#ffebe9;--bad-b:#cf222e}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;color:var(--fg);background:var(--bg)}
header{padding:16px 24px;border-bottom:1px solid var(--bd)}h1{margin:0 0 4px;font-size:20px}
.about,.counts{margin:2px 0;color:var(--mut)}h2{font-size:15px;margin:0 0 8px}h4.grp{margin:12px 0 4px;font-size:12px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}
.layout{display:grid;grid-template-columns:minmax(0,3fr) minmax(280px,1.3fr);gap:16px;padding:16px 24px}
.cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.col{border:1px solid var(--bd);border-radius:8px;padding:10px;max-height:75vh;overflow:auto}
.item{display:block;padding:6px 8px;margin:4px 0;border:1px solid var(--bd);border-radius:6px;color:inherit;text-decoration:none;background:#fff}
.item .name{font-family:ui-monospace,Consolas,monospace;font-size:12.5px;display:block}.item .sub{color:var(--mut);font-size:12px;display:block}
.item.planned{opacity:.55;border-style:dashed}.item:hover{border-color:var(--sel)}
.item.sel{outline:2px solid var(--sel);background:var(--rel)}.item.rel{background:var(--rel)}
.dim .item:not(.sel):not(.rel){opacity:.35}
.added{background:var(--add)!important;border-color:var(--add-b)!important}.changed{background:var(--chg)!important;border-color:var(--chg-b)!important}
.removed{text-decoration:line-through;opacity:.6}.conflict{background:var(--bad)!important;border-color:var(--bad-b)!important}
.legend{margin-top:8px;display:flex;gap:8px}.legend .item{display:inline-block;margin:0;font-size:12px}
aside{border:1px solid var(--bd);border-radius:8px;padding:12px;max-height:75vh;overflow:auto;position:sticky;top:8px}
aside h3{margin:0 0 8px;font-size:15px;font-family:ui-monospace,Consolas,monospace}aside h3 small{display:block;font-family:system-ui;color:var(--mut);font-weight:normal;text-transform:uppercase;font-size:11px}
dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 10px;margin:0}dt{color:var(--mut)}dd{margin:0;word-break:break-word}
code{font-family:ui-monospace,Consolas,monospace;font-size:12px}a code{color:var(--sel)}.none{color:var(--mut)}.hint{color:var(--mut)}
#report{margin:12px 24px;padding:12px;border:1px solid var(--bd);border-radius:8px}#report summary{cursor:pointer;font-weight:600}
#report .bad summary{color:var(--bad-b)}#report ul{margin:4px 0 8px;padding-left:20px}
#workflows{padding:8px 24px 32px}figure{margin:16px 0;border:1px solid var(--bd);border-radius:8px;padding:8px;overflow:auto}
figcaption{font-weight:600;margin-bottom:4px}
svg.wf .node rect{fill:#fff;stroke:#8c959f}svg.wf .node text{font:12px ui-monospace,Consolas,monospace;text-anchor:middle;fill:var(--fg)}
svg.wf .k-agent rect{fill:#ddf4ff;stroke:#54aeff}svg.wf .k-workflow rect{fill:#fbefff;stroke:#c297ff;stroke-dasharray:4 2}
svg.wf .k-start rect,svg.wf .k-join rect{fill:#f6f8fa}svg.wf .k-function rect{fill:#fff}
svg.wf .node[data-target],svg.wf .node[data-wf]{cursor:pointer}svg.wf .node.sel rect{stroke:var(--sel);stroke-width:3}
svg.wf .node.added rect{fill:var(--add);stroke:var(--add-b)}svg.wf .node.changed rect{fill:var(--chg);stroke:var(--chg-b)}
svg.wf .node.conflict rect{fill:var(--bad);stroke:var(--bad-b)}
svg.wf .edge{fill:none;stroke:#8c959f;stroke-width:1.3}svg.wf .cond rect{fill:#fff;stroke:#d0d7de}svg.wf .cond text{font:11px system-ui;text-anchor:middle;fill:var(--mut)}
"""

JS = """
(function(){
function clear(){document.querySelectorAll('.sel,.rel').forEach(function(e){e.classList.remove('sel','rel');});
document.querySelectorAll('.detail').forEach(function(e){e.hidden=true;});}
function select(id){clear();var el=document.getElementById(id);var cols=document.querySelector('.cols');
if(el){el.classList.add('sel');(el.dataset.links||'').split(' ').forEach(function(l){var x=l&&document.getElementById(l);if(x)x.classList.add('rel');});
cols.classList.add('dim');el.scrollIntoView({block:'nearest'});}else{cols.classList.remove('dim');}
var d=document.getElementById('d-'+id);if(d){d.hidden=false;document.querySelector('#detail .hint').hidden=true;}
document.querySelectorAll('svg.wf .node[data-target]').forEach(function(n){if(n.dataset.target===id)n.classList.add('sel');});}
document.addEventListener('click',function(ev){var t=ev.target.closest('[data-target]');
if(t){ev.preventDefault();select(t.dataset.target);return;}
var w=ev.target.closest('[data-wf]');if(w){document.getElementById(w.dataset.wf).scrollIntoView({behavior:'smooth'});}});
document.addEventListener('keydown',function(ev){if(ev.key==='Enter'){var t=document.activeElement.closest&&document.activeElement.closest('[data-target]');if(t)select(t.dataset.target);}});
})();
"""

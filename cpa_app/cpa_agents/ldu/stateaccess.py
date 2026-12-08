"""Static scan of which session-state keys a function reads and writes (architecture map, design D3).

Recognised, where X is a state-like name (a parameter called st/state/raw/view, or a name bound from
S(...), plain(...), merged_view(...) or `<ctx>.state`), or S(...) / `<ctx>.state` used directly:
  writes  X["k"] = ...   append(X, "k", ...)   X.update(dict(k=...)) / X.update({"k": ...})   X.pop("k") / X.setdefault("k")
  reads   X.get("k")     X["k"]                collect(X, "k")   collect_dict(X, "k")
A key may be a literal, a name bound to a literal or to wkey("k", ...), or a for-loop variable over a
literal tuple. Anything else touching state with a computed key sets `dynamic`. Passing the whole state
to plain()/merged_view() marks `reads_all` (the function hands the full state to a rule)."""
import ast
from dataclasses import dataclass, field
from pathlib import Path

STATE_PARAMS = {"st", "state", "raw", "view"}
STATE_FACTORIES = {"S", "plain", "merged_view"}
WHOLE_STATE_READERS = {"plain", "merged_view"}


@dataclass
class Access:
    reads: set = field(default_factory=set)
    writes: set = field(default_factory=set)
    pwrites: set = field(default_factory=set)      # writes made through append()/wkey(): partitioned for parallel agents
    dynamic: bool = False
    reads_all: bool = False
    calls: set = field(default_factory=set)        # same-module functions called with state

    def merge(self, other: "Access") -> None:
        self.reads |= other.reads
        self.writes |= other.writes
        self.pwrites |= other.pwrites
        self.dynamic |= other.dynamic
        self.reads_all |= other.reads_all

    def as_dict(self) -> dict:
        return {"reads": sorted(self.reads), "writes": sorted(self.writes),
                "partitioned_writes": sorted(self.pwrites), "dynamic": self.dynamic,
                "reads_all": self.reads_all}


def _fname(call: ast.Call) -> str | None:
    f = call.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None


class _Visitor(ast.NodeVisitor):
    def __init__(self, fn: ast.FunctionDef, module_funcs: set):
        self.acc = Access()
        self.module_funcs = module_funcs
        self.state_names = {a.arg for a in fn.args.args + fn.args.kwonlyargs if a.arg in STATE_PARAMS}
        self.keys: dict[str, set] = {}             # name -> literal key values it can hold
        self.wkeys: set = set()                    # names bound from wkey(...)

    # ---- what counts as state, and what a key expression resolves to ----
    def is_state(self, node) -> bool:
        if isinstance(node, ast.Name):
            return node.id in self.state_names
        if isinstance(node, ast.Attribute):
            return node.attr == "state"
        if isinstance(node, ast.Call):
            return _fname(node) == "S"
        return False

    def key_of(self, node) -> set | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return {node.value}
        if isinstance(node, ast.Name) and node.id in self.keys:
            return self.keys[node.id]
        return None

    def _key(self, node, into: set) -> None:
        k = self.key_of(node)
        if k is None:
            self.acc.dynamic = True
        else:
            into |= k

    # ---- bindings ----
    def visit_Assign(self, node: ast.Assign):
        v = node.value
        for t in node.targets:
            if isinstance(t, ast.Name):
                if isinstance(v, ast.Call) and _fname(v) in STATE_FACTORIES and v.args and \
                        (self.is_state(v.args[0]) or _fname(v) == "S"):
                    self.state_names.add(t.id)
                elif isinstance(v, ast.Attribute) and v.attr == "state":
                    self.state_names.add(t.id)
                elif isinstance(v, ast.Constant) and isinstance(v.value, str):
                    self.keys[t.id] = {v.value}
                elif isinstance(v, ast.Call) and _fname(v) == "wkey" and v.args:
                    k = self.key_of(v.args[0])
                    if k is not None:
                        self.keys[t.id] = k
                        self.wkeys.add(t.id)
            elif isinstance(t, ast.Subscript) and self.is_state(t.value):
                self._key(t.slice, self.acc.writes)
                if isinstance(t.slice, ast.Name) and t.slice.id in self.wkeys:
                    self.acc.pwrites |= self.keys[t.slice.id]
        self.generic_visit(node)

    def visit_For(self, node: ast.For):
        if isinstance(node.iter, (ast.Tuple, ast.List)):
            names = [node.target] if isinstance(node.target, ast.Name) else \
                list(node.target.elts) if isinstance(node.target, ast.Tuple) else []
            for i, n in enumerate(names):
                if not isinstance(n, ast.Name):
                    continue
                vals = set()
                for el in node.iter.elts:
                    item = el.elts[i] if isinstance(node.target, ast.Tuple) and isinstance(el, ast.Tuple) \
                        and i < len(el.elts) else el
                    if isinstance(item, ast.Constant) and isinstance(item.value, str):
                        vals.add(item.value)
                if vals:
                    self.keys[n.id] = vals
        self.generic_visit(node)

    # ---- accesses ----
    def visit_Subscript(self, node: ast.Subscript):
        if isinstance(node.ctx, ast.Load) and self.is_state(node.value):
            self._key(node.slice, self.acc.reads)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call):
        name = _fname(node)
        f = node.func
        if isinstance(f, ast.Attribute) and self.is_state(f.value):
            if f.attr == "get" and node.args:
                self._key(node.args[0], self.acc.reads)
            elif f.attr in ("pop", "setdefault") and node.args:
                self._key(node.args[0], self.acc.writes)
            elif f.attr == "update":
                self._update(node)
        elif name in ("append", "collect", "collect_dict") and len(node.args) >= 2 and self.is_state(node.args[0]):
            self._key(node.args[1], self.acc.writes if name == "append" else self.acc.reads)
            if name == "append" and self.key_of(node.args[1]):
                self.acc.pwrites |= self.key_of(node.args[1])
        elif name in WHOLE_STATE_READERS and node.args and self.is_state(node.args[0]):
            self.acc.reads_all = True
        elif name in self.module_funcs and any(self.is_state(a) for a in node.args):
            self.acc.calls.add(name)
        self.generic_visit(node)

    def _update(self, node: ast.Call):
        arg = node.args[0] if node.args else None
        if isinstance(arg, ast.Call) and _fname(arg) == "dict":
            self.acc.writes |= {k.arg for k in arg.keywords if k.arg}
            self.acc.dynamic |= any(k.arg is None for k in arg.keywords)
        elif isinstance(arg, ast.Dict):
            for k in arg.keys:
                self._key(k, self.acc.writes) if k is not None else setattr(self.acc, "dynamic", True)
        else:
            self.acc.dynamic = True
        self.acc.writes |= {k.arg for k in node.keywords if k.arg}


def scan_source(source: str) -> dict[str, Access]:
    """Access per top-level function, with same-module helpers called with state merged in (one level)."""
    tree = ast.parse(source)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    direct = {}
    for name, fn in funcs.items():
        v = _Visitor(fn, set(funcs))
        v.visit(fn)
        direct[name] = v.acc
    out = {}
    for name, acc in direct.items():
        total = Access(set(acc.reads), set(acc.writes), set(acc.pwrites), acc.dynamic, acc.reads_all, set(acc.calls))
        for helper in acc.calls - {name}:
            total.merge(direct[helper])
        out[name] = total
    return out


def scan_file(path: str | Path) -> dict[str, Access]:
    return scan_source(Path(path).read_text(encoding="utf-8"))

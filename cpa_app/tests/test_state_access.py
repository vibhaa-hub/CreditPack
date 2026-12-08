"""Static state-access scan (architecture-map spec: map covers tools and state; dynamic access flagged)."""
from pathlib import Path

from cpa_agents.ldu.stateaccess import scan_file, scan_source

TOOLS = Path(__file__).resolve().parents[1] / "cpa_agents" / "tools"


def one(src: str):
    return next(iter(scan_source(src).values())).as_dict()


def test_subscript_write_and_get_read():
    a = one("def t(x, tool_context):\n    st = S(tool_context)\n    st['parties'] = st.get('parties', []) + [x]\n")
    assert a == {"reads": ["parties"], "writes": ["parties"], "partitioned_writes": [], "dynamic": False,
                 "reads_all": False}


def test_partitioned_writes_are_those_through_append_or_wkey():
    a = one("def t(tool_context):\n    st = S(tool_context)\n    append(st, 'checks', 1, tool_context)\n"
            "    k = wkey('sections', tool_context)\n    st[k] = {}\n    st['case_halted'] = True\n")
    assert a["writes"] == ["case_halted", "checks", "sections"]
    assert a["partitioned_writes"] == ["checks", "sections"]


def test_append_collect_and_subscript_read():
    a = one("def t(tool_context):\n    st = S(tool_context)\n    append(st, 'checks', 1, tool_context)\n"
            "    collect(st, 'hits_open'); collect_dict(st, 'sections'); return st['case_id']\n")
    assert a["writes"] == ["checks"] and a["reads"] == ["case_id", "hits_open", "sections"]


def test_wkey_and_literal_bound_names():
    a = one("def t(tool_context):\n    st = S(tool_context)\n    k = wkey('sections', tool_context)\n"
            "    name = 'notes'\n    st[k] = {}\n    st.get(name)\n")
    assert a["writes"] == ["sections"] and a["reads"] == ["notes"] and not a["dynamic"]


def test_update_pop_setdefault():
    a = one("def t(tool_context):\n    st = S(tool_context)\n    st.update(dict(case_id=1, dealer_name=2))\n"
            "    st.update({'checklist': 3})\n    st.pop('submitted', None)\n")
    assert a["writes"] == ["case_id", "checklist", "dealer_name", "submitted"]


def test_loop_over_literal_tuple_resolves_key():
    a = one("def evaluate(state):\n    for key, what in (('lending_request', 'x'), ('pricing_authorised_by', 'y')):\n"
            "        state.get(key)\n")
    assert a["reads"] == ["lending_request", "pricing_authorised_by"] and not a["dynamic"]


def test_computed_key_is_dynamic():
    a = one("def t(name, tool_context):\n    st = S(tool_context)\n    st[name + '_x'] = 1\n")
    assert a["dynamic"] and a["writes"] == []


def test_whole_state_handed_to_a_rule():
    a = one("def t(tool_context):\n    st = S(tool_context)\n    return evaluate(merged_view(st))\n")
    assert a["reads_all"]


def test_helper_followed_one_level():
    acc = scan_source("def _save(st, v):\n    st['facilities'] = v\n\n"
                      "def record(tool_context):\n    st = S(tool_context)\n    _save(st, 1)\n")
    assert acc["record"].writes == {"facilities"}


def test_real_tools():
    entity = scan_file(TOOLS / "entity.py")
    assert "parties" in entity["record_party"].writes
    assert "parties" in entity["compare_with_registry"].writes
    assert "sections" in scan_file(TOOLS / "narrative.py")["save_template_section"].writes
    assert scan_file(TOOLS / "assembly.py")["run_completeness_gate"].reads_all

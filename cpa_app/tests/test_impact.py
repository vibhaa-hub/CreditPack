"""Impact report (architecture-map spec: impact report, touch points, conflicts, concurrency)."""
import json

import pytest

from cpa_agents.ldu import archmap, impact


@pytest.fixture(scope="module")
def base():
    return archmap.load_checked_in()


def agent(name="valuation_check_agent", **kw):
    a = {"name": name, "ldu": "valuation", "capabilities": ["CAP-05"], "skill": "cpa-valuation",
         "tools": ["record_valuation"], "place": {"workflow": "preparation", "after": "financial_analysis_agent"}}
    a.update(kw)
    return a


def proposal(**agent_kw):
    return {"ldus": [{"name": "valuation", "kind": "agent", "status": "active", "capabilities": ["CAP-05"],
                      "tool_modules": ["valuation"]}],
            "tools": [{"name": "record_valuation", "module": "valuation", "reads": ["security"],
                       "writes": ["valuations"]}],
            "agents": [agent(**agent_kw)]}


# ---------- concurrency (D5) ----------
def test_concurrency_from_graph(base):
    pairs = impact.concurrent_agents(base)
    c = lambda a, b: frozenset((a, b)) in pairs
    assert c("dd_sanctions_agent", "dd_identity_agent") and c("dd_identity_agent", "dd_adverse_media_agent") and c("dd_sanctions_agent", "dd_adverse_media_agent")
    assert c("entity_structure_agent", "document_ingestion_agent") and not c("entity_structure_agent", "bureau_external_agent")
    assert not any("gap_consolidator_agent" in p for p in pairs)
    assert not c("entity_structure_agent", "dd_sanctions_agent")                     # sequential on the same branch
    assert not c("pack_transmit_agent", "post_approval_agent")                      # different workflows


def test_conditional_branches_are_not_concurrent():
    m = {"workflows": {"w": {"nodes": {"__START__": "start", "g": "function", "a": "agent", "b": "agent"},
                             "edges": [["__START__", "g", None], ["g", "a", "pass"], ["g", "b", "blocked"]]}},
         "agents": {}}
    assert impact.concurrent_agents(m) == set()


def test_todays_map_has_no_conflicts(base):
    assert impact.races(base) == []
    assert impact.structural_conflicts(base) == []


# ---------- proposals (D6, D7) ----------
def test_overlapping_writer(base):
    r = impact.report(base, prop=proposal(writes=["checks"]))
    assert any(o.startswith("agent valuation_check_agent writes checks, also written by") and "dd_identity_agent" in o
               for o in r["overlaps"])


def test_touch_points_for_new_agent_after_gap_consolidator(base):
    p = proposal()
    p["agents"][0]["place"] = {"workflow": "preparation", "after": "gap_consolidator_agent"}
    r = impact.report(base, prop=p)
    tp = "\n".join(r["touch_points"])
    for needle in ("manifest.yaml: add valuation_check_agent", "mesh/agents.py", "orchestrator.py: place valuation_check_agent in "
                   "workflow preparation", "BY_SPECIALIST", "skills/cpa-valuation/SKILL.md", "architecture_map.json",
                   "architecture doc", "docker-compose.yml"):
        assert needle in tp, needle
    edges = impact.apply(base, p)[0]["workflows"]["preparation"]["edges"]
    assert ["gap_consolidator_agent", "valuation_check_agent", None] in edges and ["valuation_check_agent", "pack_request_agent", None] in edges
    assert ["gap_consolidator_agent", "pack_request_agent", None] not in edges


def test_race_on_the_document_branch(base):
    p = proposal(writes=["parties"], place={"workflow": "preparation", "parallel_with": "document_ingestion_agent"})
    r = impact.report(base, prop=p)
    assert "state key parties is written by concurrent agents entity_structure_agent and valuation_check_agent without " \
           "partitioning" in r["conflicts"]


def test_sequential_writer_is_an_overlap(base):
    p = proposal(writes=["info_requests"], place={"workflow": "preparation", "after": "gap_consolidator_agent"})
    r = impact.report(base, prop=p)
    assert r["conflicts"] == []
    assert any("writes info_requests, also written by" in o and "gap_consolidator_agent" in o for o in r["overlaps"])


def test_unknown_capability_conflicts(base, tmp_path):
    p = proposal(capabilities=["CAP-13"])
    r = impact.report(base, prop=p)
    assert "LDU valuation names unknown capability CAP-13" in r["conflicts"]
    f = tmp_path / "p.yaml"
    f.write_text(json.dumps(p), encoding="utf-8")                       # JSON is valid YAML
    assert impact.main([str(f)]) == 1


def test_overlap_only_exits_zero(base, tmp_path, capsys):
    f = tmp_path / "p.yaml"
    f.write_text(json.dumps(proposal()), encoding="utf-8")
    assert impact.main([str(f), "--json"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["conflicts"] == []
    assert any("shares capability CAP-05 with LDU financial" in o for o in out["overlaps"])


@pytest.mark.parametrize("mutate,msg", [
    (lambda p: p["agents"][0].update(name="entity_structure_agent"), "agent name entity_structure_agent is already in use"),
    (lambda p: p["ldus"][0].update(name="pack") or p["agents"][0].update(ldu="pack"),
     "LDU name pack is already in use"),
    (lambda p: p["tools"][0].update(name="record_party"), "tool name record_party is already in use"),
    (lambda p: p["ldus"][0].update(tool_modules=[]), "tool valuation.record_valuation has no owning LDU"),
    (lambda p: p["agents"][0].update(tools=["no_such_tool"]), "unknown tool no_such_tool"),
    (lambda p: p["agents"][0].update(place={"workflow": "preparation", "after": "nowhere"}), "no node 'nowhere'"),
])
def test_invalid_proposals_conflict(base, mutate, msg):
    p = proposal()
    mutate(p)
    assert any(msg in c for c in impact.report(base, prop=p)["conflicts"]), msg


def test_naming_rule_conflicts(base, tmp_path):
    """Scenario: Agent name breaks the naming rule."""
    p = proposal(name="valuation", ldu="valuation-agent")
    p["ldus"][0]["name"] = "valuation-agent"
    r = impact.report(base, prop=p)
    assert any("agent name valuation (LDU valuation-agent): agent names are snake_case and end in _agent" in c
               for c in r["conflicts"])
    assert any("LDU name valuation-agent: LDU names are kebab-case and do not contain 'agent'" in c
               for c in r["conflicts"])
    f = tmp_path / "p.yaml"
    f.write_text(json.dumps(p), encoding="utf-8")
    assert impact.main([str(f)]) == 1


def test_old_capability_id_conflicts(base):
    p = proposal(capabilities=["DU-05"])
    assert any("capability DU-05 is not of the form CAP-nn" in c for c in impact.report(base, prop=p)["conflicts"])


def test_change_flag_allows_existing_agent(base):
    p = {"agents": [{"name": "gap_consolidator_agent", "ldu": "evidence", "tools": ["check_register"], "change": True}]}
    assert impact.report(base, prop=p)["conflicts"] == []


def test_agent_in_two_ldus_conflicts(base):
    m = json.loads(json.dumps(base))
    m["ldus"]["pack"]["agents"].append("intake_classifier_agent")
    assert any("agent intake_classifier_agent is in more than one LDU" in c for c in impact.structural_conflicts(m))


# ---------- working tree (no proposal) ----------
def test_working_tree_diff(base, monkeypatch, capsys):
    from cpa_agents import tools
    assert impact.main([]) == 0
    capsys.readouterr()
    monkeypatch.setitem(tools.BY_SPECIALIST, "intake_classifier",
                        tools.BY_SPECIALIST["intake_classifier"] + [tools.record_note])
    assert impact.main(["--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert set(r) >= {"changes", "conflicts", "overlaps", "touch_points"}
    assert {"kind": "agent", "name": "intake_classifier_agent", "change": "changed", "fields": ["tools", "writes"]} \
        in r["changes"]
    assert any(c["kind"] == "tool" and c["name"] == "documents.record_note" for c in r["changes"])
    tp = "\n".join(r["touch_points"])
    assert "BY_SPECIALIST" in tp and "architecture_map.json" in tp


# ---------- reuse suggestions and reasons (design D5, D6) ----------
def _reuse(r, kind, item):
    return [s for s in r["reuse"] if s["kind"] == kind and s["item"] == item]


def test_reuse_capability_already_served(base):
    """Scenario: Capability already served."""
    r = impact.report(base, prop=proposal())
    s = _reuse(r, "ldu", "valuation")
    assert s and s[0]["candidates"] == ["financial"] and "CAP-05" in s[0]["why"]
    assert "ldu valuation has reuse candidates and gives no reason" in r["warnings"]
    assert not r["conflicts"]                                         # reuse never fails the report


def test_reuse_tool_already_writes_the_key(base):
    """Scenario: Tool already writes the key."""
    p = proposal()
    p["tools"].append({"name": "save_facility_row", "module": "valuation", "writes": ["facilities"]})
    r = impact.report(base, prop=p)
    s = _reuse(r, "tool", "valuation.save_facility_row")
    assert s and "financial.record_facility" in s[0]["candidates"] and "facilities" in s[0]["why"]


def test_reuse_agent_writing_a_key_existing_tools_write(base):
    r = impact.report(base, prop=proposal(writes=["facilities"]))
    assert any("financial.record_facility" in s["candidates"] for s in _reuse(r, "agent", "valuation_check_agent")
               if "facilities" in s["why"])


def test_reuse_similar_agent(base):
    r = impact.report(base, prop=proposal(tools=[], writes=["facilities"]))
    sim = [s for s in _reuse(r, "agent", "valuation_check_agent") if "mostly" in s["why"]]
    assert sim and "financial_analysis_agent" in sim[0]["candidates"]


def test_reuse_skill_for_the_same_capability(base):
    """Scenario: Skill for the same capability."""
    r = impact.report(base, prop=proposal())
    s = [x for x in _reuse(r, "agent", "valuation_check_agent") if "skill" in x["why"]]
    assert s and "cpa-financial-analysis (tool group financial_analysis)" in s[0]["candidates"]
    assert "cpa-valuation is new" in s[0]["why"]


def test_reason_given_silences_the_warning(base):
    """Scenarios: No reason given / Reason given."""
    p = proposal()
    r = impact.report(base, prop=p)
    assert "ldu valuation has reuse candidates and gives no reason" in r["warnings"]
    p["ldus"][0]["reason"] = "different model and scaling from financial"
    p["agents"][0]["reason"] = "separate review step"
    r = impact.report(base, prop=p)
    assert not [w for w in r["warnings"] if "reuse candidates" in w]
    s = _reuse(r, "ldu", "valuation")[0]
    assert s["reason"] == "different model and scaling from financial"
    assert "(reason: different model and scaling from financial)" in impact.render(r)


def test_reuse_does_not_change_exit_status(base, tmp_path, capsys):
    import yaml
    f = tmp_path / "p.yaml"
    f.write_text(yaml.safe_dump(proposal()), encoding="utf-8")
    assert impact.main([str(f)]) == 0
    out = capsys.readouterr().out
    assert "Reuse (" in out and "ldu valuation: already serves CAP-05: financial" in out


def test_help_example_has_no_conflicts_or_reuse_warnings(base):
    import yaml
    r = impact.report(base, prop=yaml.safe_load(impact.PROPOSAL_HELP))
    assert r["conflicts"] == []
    assert not [w for w in r["warnings"] if "reuse candidates" in w]
    assert all(s.get("reason") for s in r["reuse"])


def test_no_reuse_warnings_in_working_tree_mode(base):
    cur = json.loads(json.dumps(base))
    cur["ldus"]["valuation"] = {**base["ldus"]["financial"], "agents": [], "parallel": []}
    r = impact.report(base, current=cur)
    assert _reuse(r, "ldu", "valuation") and not [w for w in r["warnings"] if "reuse candidates" in w]


# ---------- conflict items and the overlay view (design D4) ----------
def test_conflict_items_for_a_race(base):
    p = proposal(writes=["parties"], place={"workflow": "preparation", "parallel_with": "document_ingestion_agent"})
    items = impact.report(base, prop=p)["conflict_items"]
    for i in ({"kind": "agent", "name": "entity_structure_agent"}, {"kind": "agent", "name": "valuation_check_agent"},
              {"kind": "state_key", "name": "parties"}):
        assert i in items


def test_conflict_items_for_names_and_capabilities(base):
    r = impact.report(base, prop=proposal(capabilities=["CAP-13"]))
    assert {"kind": "capability", "name": "CAP-13"} in r["conflict_items"]
    p = proposal()
    p["ldus"][0]["name"] = "valuation-agent"
    p["agents"][0]["ldu"] = "valuation-agent"
    assert {"kind": "ldu", "name": "valuation-agent"} in impact.report(base, prop=p)["conflict_items"]
    assert impact.report(base, prop=proposal())["conflict_items"] == []


def _tag(page, elem_id):
    import re
    return re.search(r'<a [^>]*id="' + re.escape(elem_id) + r'"[^>]*>', page).group(0)


def test_overlay_new_agent_in_a_proposal(base):
    """Scenario: New agent in a proposal."""
    from cpa_agents.ldu import archview
    r, m = impact.report_with_map(base, prop=proposal())
    page = archview.render(m, overlay=r, base=base)
    assert "added" in _tag(page, "ldu:valuation") and "added" in _tag(page, "agent:valuation_check_agent")
    assert "cap:CAP-05" in _tag(page, "ldu:valuation") and "ldu:valuation" in _tag(page, "cap:CAP-05")
    assert 'class="node k-agent added"' in page and 'data-node="valuation_check_agent"' in page
    rep = page[page.index('id="report"'):page.index("</section>", page.index('id="report"'))]
    for title in ("Changes", "Conflicts (0)", "Overlaps", "Reuse", "Warnings", "Touch points"):
        assert title in rep
    assert "ldu valuation: already serves CAP-05: financial" in rep
    assert "cpa_agents/ldu/manifest.yaml: LDU valuation" in rep
    assert 'class="legend"' in page


def test_overlay_conflict_shown(base):
    """Scenario: Conflict shown."""
    from cpa_agents.ldu import archview
    p = proposal(writes=["parties"], place={"workflow": "preparation", "parallel_with": "document_ingestion_agent"})
    r, m = impact.report_with_map(base, prop=p)
    page = archview.render(m, overlay=r, base=base)
    assert "conflict" in _tag(page, "agent:valuation_check_agent")
    assert "conflict" in _tag(page, "agent:entity_structure_agent")
    assert 'class="detail conflict" id="d-key:parties"' in page
    assert 'class="rep bad"' in page


def test_overlay_removed_item_from_base(base):
    from cpa_agents.ldu import archview
    cur = json.loads(json.dumps(base))
    cur["ldus"]["telemetry"]["capabilities"] = []
    cur["ldus"]["review-scheduler"]["capabilities"] += ["CAP-12"]
    del cur["ldus"]["telemetry"]
    r = impact.report(base, current=cur)
    page = archview.render(cur, overlay=r, base=base)
    assert "removed" in _tag(page, "ldu:telemetry")


def test_impact_html_command(base, tmp_path, capsys):
    import yaml
    f, out = tmp_path / "p.yaml", tmp_path / "p.html"
    f.write_text(impact.PROPOSAL_HELP, encoding="utf-8")
    assert impact.main([str(f), "--html", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "with proposal p.yaml" in text and "added" in _tag(text, "agent:valuation_check_agent")
    assert "wrote" in capsys.readouterr().out


# ---------- changes since a git ref (design D7) ----------
def _legacy(m):
    """The current map written the old way: ast_units/DU-nn, `<x>-agent` LDUs, agents without `_agent`."""
    from cpa_agents.ldu.manifest import LEGACY_AGENT_NAMES, LEGACY_LDU_NAMES
    old_a = {v: k for k, v in LEGACY_AGENT_NAMES.items()}
    old_u = {v: k for k, v in LEGACY_LDU_NAMES.items()}
    a, u, du = (lambda x: old_a.get(x, x)), (lambda x: old_u.get(x, x)), (lambda c: "DU-" + c[4:])
    m = json.loads(json.dumps(m))
    m["ast_units"] = {du(k): v for k, v in m.pop("capabilities").items()}
    m["ldus"] = {u(n): {**{k: v for k, v in x.items() if k != "capabilities"},
                        "ast_units": [du(c) for c in x["capabilities"]], "agents": [a(y) for y in x["agents"]],
                        "parallel": [a(y) for y in x["parallel"]]} for n, x in m["ldus"].items()}
    m["agents"] = {a(n): {**x, "ldu": u(x["ldu"]), "output_key": f"{a(n)}_summary"} for n, x in m["agents"].items()}
    for t in m["tools"].values():
        t["used_by"] = [a(y) for y in t["used_by"]]
        t["owner_ldu"] = u(t["owner_ldu"]) if t["owner_ldu"] else None
    for g in m["workflows"].values():
        g["nodes"] = {(a(n) if k == "agent" else n): k for n, k in g["nodes"].items()}
        g["edges"] = [[a(x), a(y), c] for x, y, c in g["edges"]]
    for s in m["state_keys"].values():
        s["written_by_agents"] = [a(y) for y in s["written_by_agents"]]
        s["read_by_agents"] = [a(y) for y in s["read_by_agents"]]
    return m


def test_legacy_map_upgrades_to_current_names(base):
    old = _legacy(base)
    assert "narrative-agent" in old["ldus"] and "nd_critic" in old["agents"] and "DU-05" in old["ast_units"]
    up = impact.upgrade_legacy(old)
    assert impact.diff(up, base) == []
    assert up["agents"]["nd_critic_agent"]["tool_group"] == base["agents"]["nd_critic_agent"]["tool_group"]
    assert "post_approval" in up["workflows"]                         # workflow names are not agent names


def test_since_after_the_map_is_regenerated(base, monkeypatch, capsys):
    """Scenario: After the map is regenerated: the working tree matches the checked-in map, but the
    map at the ref predates the agent, so the agent shows as added."""
    from cpa_agents.ldu import archmap
    old = json.loads(json.dumps(base))
    del old["agents"]["bureau_external_agent"]
    old["ldus"]["master-data"]["agents"].remove("bureau_external_agent")
    monkeypatch.setattr(impact, "map_at", lambda ref: old)
    monkeypatch.setattr(archmap, "generate", lambda: base)
    assert impact.main(["--since", "main", "--json"]) == 0
    r = json.loads(capsys.readouterr().out)
    assert {"kind": "agent", "name": "bureau_external_agent", "change": "added"} in r["changes"]
    assert impact.report(base, current=base)["changes"] == []          # against the checked-in map: nothing


def _git(cwd, *args):
    import subprocess
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def map_repo(tmp_path, monkeypatch):
    import shutil
    from cpa_agents.ldu import archmap
    if not shutil.which("git"):
        pytest.skip("needs git")
    path = tmp_path / "cpa_app" / "cpa_agents" / "ldu" / "architecture_map.json"
    path.parent.mkdir(parents=True)
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    _git(tmp_path, "config", "user.name", "test")
    monkeypatch.setattr(archmap, "MAP_PATH", path)
    return tmp_path, path


def test_since_reads_the_map_from_git(base, map_repo):
    root, path = map_repo
    path.write_text(json.dumps(_legacy(base)), encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "old map")
    assert impact.diff(impact.map_at("HEAD"), base) == []


def test_since_unknown_ref_or_missing_map(map_repo, capsys):
    """Scenario: Unknown ref."""
    root, path = map_repo
    (root / "README").write_text("x", encoding="utf-8")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "no map yet")
    assert impact.main(["--since", "no-such-ref"]) == 2
    err = capsys.readouterr()
    assert "unknown git ref 'no-such-ref'" in err.err and "Changes" not in err.out
    assert impact.main(["--since", "HEAD"]) == 2
    assert "does not exist at HEAD" in capsys.readouterr().err


def test_since_refuses_a_proposal(tmp_path):
    with pytest.raises(SystemExit) as e:
        impact.main([str(tmp_path / "p.yaml"), "--since", "main"])
    assert e.value.code == 2

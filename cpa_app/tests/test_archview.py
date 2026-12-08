"""Architecture view (architecture-map spec: "Architecture view", "Agent detail in the view",
"Workflow graphs in the view", "The view works offline")."""
import re

import pytest

from cpa_agents.ldu import archmap, archview


@pytest.fixture(scope="module")
def m():
    return archmap.load_checked_in()


@pytest.fixture(scope="module")
def page(m):
    return archview.render(m)


def _block(page: str, elem_id: str) -> str:
    """The HTML of the element with this id, up to its closing tag (details are flat divs)."""
    start = page.index(f'id="{elem_id}"')
    return page[start:page.index("</div>", start)]


def _links(page: str, elem_id: str) -> set:
    tag = re.search(r'<a [^>]*id="' + re.escape(elem_id) + r'"[^>]*>', page).group(0)
    return set(re.search(r'data-links="([^"]*)"', tag).group(1).split())


def test_capability_links_to_ldu_and_agent(page):
    """Scenario: Capability to agent."""
    assert "ldu:financial" in _links(page, "cap:CAP-05")
    assert "agent:financial_analysis_agent" in _links(page, "ldu:financial")
    assert "agent:financial_analysis_agent" in _links(page, "cap:CAP-05")
    assert {"ldu:financial", "cap:CAP-05"} <= _links(page, "agent:financial_analysis_agent")
    agents_col = page[page.index('id="col-agents"'):page.index("</section>", page.index('id="col-agents"'))]
    fin = agents_col.index('<h4 class="grp">financial</h4>')
    assert fin < agents_col.index('id="agent:financial_analysis_agent"') < agents_col.index("<h4", fin + 1)


def test_every_capability_ldu_and_agent_is_shown(m, page):
    for c in m["capabilities"]:
        assert f'id="cap:{c}"' in page
    for n in m["ldus"]:
        assert f'id="ldu:{n}"' in page and f'id="d-ldu:{n}"' in page
    for a in m["agents"]:
        assert f'id="agent:{a}"' in page and f'id="d-agent:{a}"' in page
    for t in m["tools"]:
        assert f'id="d-tool:{t}"' in page


def test_planned_ldu_marked_apart(page):
    """Scenario: Planned LDU."""
    ldus = page[page.index('id="col-ldus"'):page.index("</section>", page.index('id="col-ldus"'))]
    planned_at = ldus.index('<h4 class="grp">Planned</h4>')
    assert ldus.index('id="ldu:telemetry"') > planned_at and ldus.index('id="ldu:financial"') < planned_at
    tag = re.search(r'<a [^>]*id="ldu:telemetry"[^>]*>', page).group(0)
    assert "planned" in tag


def test_agent_detail(page):
    """Scenario: Agent detail."""
    d = _block(page, "d-agent:dd_summary_agent")
    assert 'data-target="ldu:due-diligence"' in d
    assert "<code>dd_summary</code>" in d                                   # tool group
    assert "<code>cpa-due-diligence-screening</code>" in d                   # skill
    assert re.search(r'data-target="tool:[a-z_]+\.check_register"', d)
    assert 'href="#wf-due_diligence"' in d


def test_state_key_detail_lists_readers_and_writers(m, page):
    d = _block(page, "d-key:facilities")
    for tid in m["state_keys"]["facilities"]["written_by_tools"]:
        assert f'data-target="tool:{tid}"' in d


def test_parallel_branches_share_a_layer(m):
    """Scenario: Parallel branches."""
    prep = m["workflows"]["preparation"]
    lay = archview.layers(prep)
    assert lay["entity_structure_agent"] == lay["document_ingestion_agent"]
    assert lay["evidence_join"] > lay["entity_structure_agent"]


def test_workflow_svg(m, page):
    for w in m["workflows"]:
        assert f'id="wf-{w}"' in page
    svg = archview.workflow_svg("preparation", m["workflows"]["preparation"])
    ent = re.search(r'data-layer="(\d+)" data-node="entity_structure_agent"', svg).group(1)
    doc = re.search(r'data-layer="(\d+)" data-node="document_ingestion_agent"', svg).group(1)
    assert ent == doc
    assert 'data-from="entity_structure_agent" data-to="due_diligence"' in svg or \
        'data-from="entity_structure_agent" data-to="evidence_join"' in svg
    assert 'data-to="evidence_join"' in svg
    sub = archview.workflow_svg("submission", m["workflows"]["submission"])
    assert 'data-from="submission_gate" data-to="pack_transmit_agent" data-cond="pass"' in sub
    assert 'data-from="submission_gate" data-to="report_blocked" data-cond="blocked"' in sub
    assert ">pass</text>" in sub and ">blocked</text>" in sub
    assert 'data-wf="wf-due_diligence"' in archview.workflow_svg("preparation", m["workflows"]["preparation"],
                                                                  workflows=m["workflows"])


def test_page_loads_nothing_from_elsewhere(page):
    """Scenario: No network."""
    assert not re.search(r'(?:src|href)\s*=\s*"(?!#)[^"]*', page)
    assert not re.search(r"url\((?!#)", page)
    assert "<link" not in page and "@import" not in page and "<script src" not in page
    assert "https://" not in page
    assert not re.findall(r"http://(?!www\.w3\.org/2000/svg)", page)      # only the SVG namespace


def test_names_are_escaped():
    m = {"capabilities": {"CAP-01": {"name": "<b>x</b>", "domain": "d"}}, "ldus": {}, "agents": {}, "tools": {},
         "workflows": {}, "gate": {"reads": []}}
    page = archview.render(m)
    assert "<b>x</b>" not in page and "&lt;b&gt;x&lt;/b&gt;" in page


def test_archmap_html_command(tmp_path):
    out = tmp_path / "view.html"
    assert archmap.main(["--html", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert text.startswith("<!DOCTYPE html>") and 'id="agent:financial_analysis_agent"' in text

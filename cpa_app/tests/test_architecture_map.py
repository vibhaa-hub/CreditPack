"""As-is architecture map (architecture-map spec)."""
import pytest

from cpa_agents.ldu import archmap


@pytest.fixture(scope="module")
def generated():
    return archmap.generate()


def test_checked_in_map_matches_the_code(generated):
    """Drift test: any architecture change must regenerate the map in the same change."""
    assert archmap.MAP_PATH.exists(), f"no architecture map: run `{archmap.REGENERATE}`"
    current = archmap.MAP_PATH.read_text(encoding="utf-8")
    assert current == archmap.dumps(generated), f"architecture map is stale: run `{archmap.REGENERATE}`"


def test_deterministic(generated):
    assert archmap.dumps(archmap.generate()) == archmap.dumps(generated)
    text = archmap.dumps(generated)
    assert "C:\\" not in text and "/Users/" not in text


def test_map_reflects_the_graph(generated):
    prep = generated["workflows"]["preparation"]
    edges = [(a, b) for a, b, _ in prep["edges"]]
    assert ("intake_classifier_agent", "entity_structure_agent") in edges and ("intake_classifier_agent", "document_ingestion_agent") in edges
    assert ("due_diligence", "evidence_join") in edges and ("document_ingestion_agent", "evidence_join") in edges
    assert ("evidence_join", "bureau_external_agent") in edges
    assert ("bureau_external_agent", "merge_evidence") in edges and ("merge_evidence", "gap_consolidator_agent") in edges
    assert prep["nodes"]["evidence_join"] == "join" and prep["nodes"]["due_diligence"] == "workflow"
    sub = generated["workflows"]["submission"]["edges"]
    assert ["submission_gate", "pack_transmit_agent", "pass"] in sub and ["submission_gate", "report_blocked", "blocked"] in sub


def test_map_reflects_state_ownership(generated):
    parties = generated["state_keys"]["parties"]
    assert {"entity.record_party", "entity.compare_with_registry"} <= set(parties["written_by_tools"])
    assert parties["written_by_agents"] == ["entity_structure_agent"]
    assert generated["tools"]["entity.record_party"]["owner_ldu"] == "entity"
    assert generated["state_keys"]["pricing_authorised_by"]["read_by_gate"]


def test_map_reflects_governance(generated):
    assert generated["human_actions"]["authorise_pricing"]["roles"] == ["pricing_authority"]
    assert generated["human_actions"]["record_outcome"] == {"roles": ["credit_underwriter"], "pack_edit": False}
    assert generated["policy"]["credit_reference_required"] == {"configured": False}
    assert generated["policy"]["financial_basis_precedence"] == {"configured": True}
    assert any(e["method"] == "POST" and e["path"] == "/api/login" for e in generated["endpoints"])
    assert generated["gate"]["rules"] == ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8"]
    assert sorted(generated["capabilities"]) == [f"CAP-{n:02d}" for n in range(1, 13)]


def test_check_fails_when_code_changes(monkeypatch, capsys):
    from cpa_agents import tools
    assert archmap.main(["--check"]) == 0
    monkeypatch.setitem(tools.BY_SPECIALIST, "intake_classifier",
                        tools.BY_SPECIALIST["intake_classifier"] + [tools.record_note])
    assert archmap.main(["--check"]) == 1
    assert archmap.REGENERATE in capsys.readouterr().err

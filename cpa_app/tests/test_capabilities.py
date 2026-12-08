"""Capabilities (CAP-nn) in the LDU manifest (deployable-units spec: LDU manifest)."""
import copy

import pytest
import yaml

from cpa_agents.ldu import capabilities
from cpa_agents.ldu.manifest import DEFAULT_PATH, ManifestError, load, parse

RAW = yaml.safe_load(DEFAULT_PATH.read_text(encoding="utf-8"))


def test_parses_all_twelve_capabilities():
    caps = capabilities.load()
    assert sorted(caps) == [f"CAP-{n:02d}" for n in range(1, 13)]
    assert caps["CAP-01"] == {"name": "RequestIntakeAndTriageUnit", "domain": "DOM-01 Origination"}
    assert caps["CAP-12"]["name"] == "GovernanceAuditTelemetryUnit"


def test_cross_references_are_not_capabilities():
    text = "├── [CAP-01] A (x | Domain: D1)\n│   └── ReEntryLink: Feeds review pack into [CAP-04] and [CAP-08].\n"
    assert list(capabilities.parse(text)) == ["CAP-01"]


def test_old_du_headings_are_not_parsed():
    assert capabilities.parse("├── [DU-01] A (x | Domain: D1)\n") == {}


def test_manifest_covers_ast_exactly():
    assert capabilities.coverage_problems(load(), capabilities.load()) == []


def test_unknown_capability_named():
    raw = copy.deepcopy(RAW)
    raw["ldus"]["intake"]["capabilities"].append("CAP-13")
    assert capabilities.coverage_problems(parse(raw), capabilities.load()) == \
        ["LDU intake names unknown capability CAP-13"]


def test_unserved_capability_named():
    raw = copy.deepcopy(RAW)
    raw["ldus"]["telemetry"]["capabilities"] = []
    assert capabilities.coverage_problems(parse(raw), capabilities.load()) == \
        ["capability CAP-12 is not served by any LDU"]


def test_old_field_name_rejected():
    raw = copy.deepcopy(RAW)
    raw["ldus"]["telemetry"]["ast_units"] = raw["ldus"]["telemetry"].pop("capabilities")
    with pytest.raises(ManifestError, match="'ast_units' was renamed to 'capabilities'"):
        parse(raw)

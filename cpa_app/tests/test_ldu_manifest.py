"""LDU manifest (deployable-units spec: manifest, every agent in exactly one LDU)."""
import copy

import pytest
import yaml

from cpa_agents.ldu.manifest import DEFAULT_PATH, ManifestError, check_agents, load, parse
from cpa_agents.mesh.agents import build
from fakes import factory

RAW = yaml.safe_load(DEFAULT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def built():
    return build(llm=factory({}))


def test_current_mapping_is_complete(built):
    m = load()
    assert len(built) == 19
    check_agents(built, m)                                   # does not raise
    assert sorted(m.assigned_agents) == sorted(built)
    assert len(m.assigned_agents) == len(set(m.assigned_agents))


def test_active_and_planned_ldus():
    m = load()
    active = [u.name for u in m.ldus.values() if u.active]
    assert len(active) == 14
    assert {u.name for u in m.ldus.values() if not u.active} == {"review-scheduler", "telemetry"}
    assert m.ldu_of("nd_critic_agent").name == "narrative"
    assert m.ldu_of("pack_transmit_agent").name == "pack"


def test_unassigned_agent_stops_startup(built):
    raw = copy.deepcopy(RAW)
    raw["ldus"]["narrative"]["agents"].remove("nd_critic_agent")
    with pytest.raises(ManifestError, match="not assigned to any LDU: nd_critic_agent"):
        check_agents(built, parse(raw))


def test_duplicated_agent_stops_startup():
    raw = copy.deepcopy(RAW)
    raw["ldus"]["pack"]["agents"].append("intake_classifier_agent")
    with pytest.raises(ManifestError, match="intake_classifier_agent is assigned to more than one LDU"):
        parse(raw)


def test_unknown_agent_stops_startup(built):
    raw = copy.deepcopy(RAW)
    raw["ldus"]["intake"]["agents"].append("ghost_agent")
    with pytest.raises(ManifestError, match="in the manifest but not built: ghost_agent"):
        check_agents(built, parse(raw))


def test_agent_in_planned_ldu_rejected(built):
    raw = copy.deepcopy(RAW)
    raw["ldus"]["review-scheduler"]["kind"] = "agent"
    raw["ldus"]["review-scheduler"]["agents"] = ["post_approval_agent"]
    raw["ldus"]["post-approval"]["agents"] = []
    with pytest.raises(ManifestError, match="planned LDU: post_approval_agent"):
        check_agents(built, parse(raw))


@pytest.mark.parametrize("mutate,msg", [
    (lambda r: r["ldus"]["intake"].update(kind="lambda"), "kind must be one of"),
    (lambda r: r["ldus"]["workbench-api"].update(agents=["x"]), "only agent LDUs can host agents"),
    (lambda r: r["ldus"]["pack"].update(parallel=["nd_critic_agent"]), "parallel agents not hosted here"),
    (lambda r: r["ldus"]["pack"].update(concurrency=0), "concurrency must be a positive integer"),
])
def test_invalid_entries(mutate, msg):
    raw = copy.deepcopy(RAW)
    mutate(raw)
    with pytest.raises(ManifestError, match=msg):
        parse(raw)


def test_partitioning_comes_from_manifest_not_build():
    """Building agents (all, or only one LDU's) does not change who partitions: the manifest does."""
    from types import SimpleNamespace as N
    from cpa_agents.ldu.manifest import get_manifest
    from cpa_agents.mesh.agents import specialist
    from cpa_agents.tools import _common
    before = set(_common.PARALLEL_AGENTS)
    assert before == set(get_manifest().parallel_agents)
    specialist("nd_security_esg_agent", "cpa-narrative-drafting", "narrative_drafter", (), section="security_esg",
               llm=factory({}))
    assert _common.PARALLEL_AGENTS == before
    assert _common.wkey("sections", N(agent_name="nd_security_esg_agent")) == "sections@nd_security_esg_agent"
    assert _common.wkey("sections", N(agent_name="nd_critic_agent")) == "sections"
    assert _common.wkey("checks", N(agent_name="dd_identity_agent")) == "checks@dd_identity_agent"


def test_manifest_parallel_set_matches_partitioned_agents():
    from cpa_agents.tools._common import PARALLEL_AGENTS
    assert PARALLEL_AGENTS >= {"dd_sanctions_agent", "dd_identity_agent", "dd_adverse_media_agent", "nd_business_background_agent",
                               "nd_management_assessment_agent", "nd_conduct_performance_agent", "nd_security_esg_agent"}
    assert not PARALLEL_AGENTS & {"dd_summary_agent", "nd_critic_agent", "intake_classifier_agent"}


def test_tool_module_ownership_from_manifest():
    from cpa_agents.ldu.manifest import check_tools
    m = load()
    assert m.tool_owner["entity"] == "entity"
    assert m.ldu("due-diligence").shared_tools == ("check_register",)
    check_tools(m)                                            # does not raise


def test_tool_module_owned_twice_rejected():
    raw = copy.deepcopy(RAW)
    raw["ldus"]["pack"]["tool_modules"].append("entity")
    with pytest.raises(ManifestError, match="tool module entity is owned by more than one LDU"):
        parse(raw)


def test_shared_tool_must_belong_to_the_ldu():
    from cpa_agents.ldu.manifest import check_tools
    raw = copy.deepcopy(RAW)
    raw["ldus"]["pack"]["shared_tools"] = ["sanctions_screen"]
    with pytest.raises(ManifestError, match="pack: shared tool sanctions_screen is not a tool of its modules"):
        check_tools(parse(raw))


def test_tool_modules_only_on_agent_ldus():
    raw = copy.deepcopy(RAW)
    raw["ldus"]["workbench-api"]["tool_modules"] = ["intake"]
    with pytest.raises(ManifestError, match="only agent LDUs can own tool modules"):
        parse(raw)


def test_agent_reads_recorded(built):
    from cpa_agents.mesh.agents import READS, SPEC
    assert {"parties", "registry_record"} <= set(READS["entity_structure_agent"])
    assert SPEC["dd_identity_agent"] == {"skill": "cpa-due-diligence-screening", "tool_group": "dd_identity",
                                   "section": "identity"}
    assert set(READS) >= set(built)


# ---------- naming rules (deployable-units spec: names show which level they belong to) ----------
@pytest.mark.parametrize("mutate,msg", [
    (lambda r: r["ldus"]["intake"]["agents"].append("valuation"),
     r"agent name valuation \(LDU intake\): agent names are snake_case and end in _agent"),
    (lambda r: r["ldus"].update({"valuation-agent": {"kind": "agent", "status": "planned"}}),
     "LDU name valuation-agent: LDU names are kebab-case and do not contain 'agent'"),
    (lambda r: r["ldus"].update({"narrative-agent": r["ldus"].pop("narrative")}),
     r"LDU names are kebab-case and do not contain 'agent' \(use narrative\)"),
    (lambda r: r["ldus"].update({"Evidence_Store": {"kind": "worker", "status": "planned"}}),
     "LDU name Evidence_Store: LDU names are kebab-case"),
    (lambda r: r["ldus"].update({"post_approval_agent": {"kind": "worker", "status": "planned"}}),
     "LDU name post_approval_agent is also an agent name"),
    (lambda r: r["ldus"]["financial"]["capabilities"].append("DU-05"),
     "LDU financial: capability DU-05 is not of the form CAP-nn"),
])
def test_naming_rules(mutate, msg):
    raw = copy.deepcopy(RAW)
    mutate(raw)
    with pytest.raises(ManifestError, match=msg):
        parse(raw)


def test_current_names_follow_the_rules():
    m = load()
    assert all(a.endswith("_agent") for a in m.assigned_agents)
    assert not any("agent" in n for n in m.ldus)


def test_legacy_names_map_to_current_ones():
    from cpa_agents.ldu.manifest import LEGACY_AGENT_NAMES, LEGACY_LDU_NAMES, current_agent_name
    m = load()
    assert sorted(LEGACY_AGENT_NAMES.values()) == sorted(m.assigned_agents)
    assert set(LEGACY_LDU_NAMES.values()) <= set(m.ldus)
    assert current_agent_name("nd_critic") == "nd_critic_agent"
    assert current_agent_name("nd_critic_agent") == "nd_critic_agent"
    assert current_agent_name("orchestrator") == "orchestrator"

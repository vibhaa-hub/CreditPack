from cpa_agents.rules.policy import NOT_CONFIGURED, from_dict, load_policy


def test_demo_policy_has_explicit_validity_and_unset_unrelated_controls():
    p = load_policy()
    assert p.version == "0.3-dt1-demo"
    assert p.get("validity_days") == dict(entity_verification=7, party_verification=7,
        registry_result=90, credit_reference_result=90, sanctions_screening=30, idv_result=365,
        adverse_media=30, financial_statements=365, kyc=365, aml=180, cra=180)
    assert p.get("review_cadence.set_A") is NOT_CONFIGURED
    assert p.get("tolerances.ownership_percentage_points") is NOT_CONFIGURED
    assert p.get("escalation_criteria") is NOT_CONFIGURED and not p.is_set("recency_window_days")
    assert repr(NOT_CONFIGURED) == "NOT CONFIGURED" and not NOT_CONFIGURED


def test_set_values_return_with_version(tmp_path):
    f = tmp_path / "policy.yaml"
    f.write_text("version: '2026.11-a'\nvalidity_days:\n  sanctions_screening: 30\n", encoding="utf-8")
    p = load_policy(f)
    assert p.version == "2026.11-a" and p.get("validity_days.sanctions_screening") == 30
    assert p.get("validity_days.idv_result") is NOT_CONFIGURED


def test_env_var_selects_file(tmp_path, monkeypatch):
    f = tmp_path / "p.yaml"
    f.write_text("version: env\nrecency_window_days: 90\n", encoding="utf-8")
    monkeypatch.setenv("CPA_POLICY_FILE", str(f))
    assert load_policy().get("recency_window_days") == 90


def test_zero_is_a_real_value_not_unset():
    assert from_dict({"tolerances": {"cashflow_reconciliation_amount": 0}}).get(
        "tolerances.cashflow_reconciliation_amount") == 0


# ---- validation on load ----
import pytest  # noqa: E402

from cpa_agents.rules.check_policy import main  # noqa: E402
from cpa_agents.rules.policy import PolicyError, validate  # noqa: E402


def _write(tmp_path, text):
    f = tmp_path / "policy.yaml"
    f.write_text(text, encoding="utf-8")
    return f


def test_shipped_policy_passes_the_check():
    assert validate(load_policy().data) == []
    assert main([]) == 0


def test_every_problem_is_reported_at_once(tmp_path):
    f = _write(tmp_path, "validity_day:\n  sanctions_screening: 30\n"
                         "validity_days:\n  sanctions_screening: thirty\n  idv: 10\n"
                         "tolerances:\n  reconciliation_pct: -1\n"
                         "credit_reference_required: 'yes'\n"
                         "financial_basis_precedence: [audited, audited]\n")
    with pytest.raises(PolicyError) as e:
        load_policy(f)
    msg = "\n".join(e.value.problems)
    for bit in ("validity_day: unknown key", "version: required", "validity_days.sanctions_screening",
                "validity_days.idv: unknown key", "tolerances.reconciliation_pct",
                "credit_reference_required", "more than once"):
        assert bit in msg, bit
    assert len(e.value.problems) == 7


def test_bad_yaml_and_missing_file_are_policy_errors(tmp_path):
    with pytest.raises(PolicyError, match="not valid YAML"):
        load_policy(_write(tmp_path, "version: [unclosed\n"))
    with pytest.raises(PolicyError, match="cannot read"):
        load_policy(tmp_path / "missing.yaml")


def test_null_zero_and_booleans_are_allowed(tmp_path):
    p = load_policy(_write(tmp_path, "version: '1'\ntolerances:\n  reconciliation_amount: 0\n"
                                     "reconciliation:\n  date_window_days: 0\n"
                                     "credit_reference_required: false\nreview_cadence:\n  set_A: 3\n"
                                     "validity_days:\n  idv_result: null\n"))
    assert p.get("tolerances.reconciliation_amount") == 0 and p.get("credit_reference_required") is False
    assert p.get("validity_days.idv_result") is NOT_CONFIGURED


def test_edit_applies_to_the_next_load(tmp_path):
    f = _write(tmp_path, "version: a\nrecency_window_days: 30\n")
    assert load_policy(f).get("recency_window_days") == 30
    f.write_text("version: b\nrecency_window_days: 60\n", encoding="utf-8")
    assert load_policy(f).version == "b" and load_policy(f).get("recency_window_days") == 60


def test_check_command_exit_codes(tmp_path, capsys):
    assert main([str(_write(tmp_path, "version: x\nrecency_window_days: 0\n"))]) == 1
    assert "recency_window_days" in capsys.readouterr().out

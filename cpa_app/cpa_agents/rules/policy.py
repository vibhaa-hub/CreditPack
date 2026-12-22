"""Governed policy parameters (BR-G05). Values come from policy.yaml (or CPA_POLICY_FILE).
Unset values are NOT_CONFIGURED; callers must treat that as a gap, never substitute a default."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

DEFAULT_FILE = Path(__file__).resolve().parents[1] / "policy.yaml"


class _NotConfigured:
    _inst = None

    def __new__(cls):
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __repr__(self):
        return "NOT CONFIGURED"

    def __bool__(self):
        return False


NOT_CONFIGURED = _NotConfigured()


@dataclass(frozen=True)
class Policy:
    version: str
    data: dict = field(default_factory=dict)

    def get(self, path: str) -> Any:
        """Dotted lookup, e.g. 'validity_days.sanctions_screening'. Missing or null -> NOT_CONFIGURED."""
        node: Any = self.data
        for part in path.split("."):
            if not isinstance(node, dict) or node.get(part) is None:
                return NOT_CONFIGURED
            node = node[part]
        return node

    def is_set(self, path: str) -> bool:
        return self.get(path) is not NOT_CONFIGURED


class PolicyError(ValueError):
    """The policy file cannot be used. `problems` lists every fault found, not only the first."""

    def __init__(self, path, problems: list[str]):
        self.path, self.problems = str(path), list(problems)
        super().__init__(f"policy file {path} is not valid:\n  - " + "\n  - ".join(self.problems))


# The shape of each parameter. A new parameter is added here together with the code that reads it,
# so a misspelt key in the file is reported instead of silently read as NOT CONFIGURED.
_VALIDITY_CLASSES = ("registry_result", "credit_reference_result", "sanctions_screening", "idv_result",
                     "adverse_media", "financial_statements", "kyc", "aml", "cra", "entity_verification", "party_verification")
_TOLERANCES = ("cashflow_reconciliation_amount", "ownership_percentage_points", "reconciliation_amount",
               "reconciliation_pct")
_TOP_LEVEL = ("version", "owner", "validity_days", "review_cadence", "tolerances", "financial_basis_precedence",
              "reconciliation", "credit_reference_required", "recency_window_days", "escalation_criteria",
              "fca_regulatory_scope")


def _is_num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _days(where: str, v, out: list[str], minimum: int = 1) -> None:
    if v is not None and not (isinstance(v, int) and not isinstance(v, bool) and v >= minimum):
        out.append(f"{where}: must be a whole number of at least {minimum}, or null; got {v!r}")


def _section(data: dict, name: str, known: tuple | None, out: list[str]) -> dict:
    sec = data.get(name)
    if sec is None:
        return {}
    if not isinstance(sec, dict):
        out.append(f"{name}: must be a mapping; got {sec!r}")
        return {}
    for k in sec:
        if known is not None and k not in known:
            out.append(f"{name}.{k}: unknown key (expected one of: {', '.join(known)})")
    return sec


def validate(data) -> list[str]:
    """Every problem in a policy document; empty when it can be used. null always means NOT CONFIGURED."""
    if not isinstance(data, dict):
        return [f"the file must be a mapping of parameters; got {type(data).__name__}"]
    out: list[str] = []
    for k in data:
        if k not in _TOP_LEVEL:
            out.append(f"{k}: unknown key (misspelt? expected one of: {', '.join(_TOP_LEVEL)})")
    if data.get("version") in (None, ""):
        out.append("version: required; bump it on every change, gate results record it")
    for k, v in _section(data, "validity_days", _VALIDITY_CLASSES, out).items():
        _days(f"validity_days.{k}", v, out)
    for k, v in _section(data, "review_cadence", None, out).items():
        _days(f"review_cadence.{k}", v, out)                          # months
    for k, v in _section(data, "tolerances", _TOLERANCES, out).items():
        if v is not None and not (_is_num(v) and v >= 0):
            out.append(f"tolerances.{k}: must be a number of at least 0, or null; got {v!r}")
    for k, v in _section(data, "reconciliation", ("date_window_days",), out).items():
        _days(f"reconciliation.{k}", v, out, minimum=0)
    order = data.get("financial_basis_precedence")
    if order is not None:
        if not (isinstance(order, list) and order and all(isinstance(b, str) and b for b in order)):
            out.append(f"financial_basis_precedence: must be a non-empty list of basis names, or null; got {order!r}")
        elif len(set(order)) != len(order):
            out.append("financial_basis_precedence: lists a basis more than once")
    crr = data.get("credit_reference_required")
    if crr is not None and not isinstance(crr, bool):
        out.append(f"credit_reference_required: must be true, false or null; got {crr!r}")
    _days("recency_window_days", data.get("recency_window_days"), out)
    return out


def load_policy(path: str | os.PathLike | None = None) -> Policy:
    """Read the policy file. It is read again on every call, so an edit applies to the next evaluation
    without a restart. Raises PolicyError, naming every problem, when the file cannot be used."""
    p = Path(path or os.getenv("CPA_POLICY_FILE") or DEFAULT_FILE)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except OSError as e:
        raise PolicyError(p, [f"cannot read the file: {e}"]) from e
    except yaml.YAMLError as e:
        raise PolicyError(p, [f"not valid YAML: {e}"]) from e
    data = {} if data is None else data
    # The existing live-mounted policy is also read by pre-upgrade workers.
    # Only the named demo profile imports this companion. Explicit null wins.
    if isinstance(data, dict) and data.get("version") == "0.3-dt1-demo" and isinstance(data.get("validity_days"), dict):
        companion = p.with_name("registry-policy.yaml")
        if not companion.exists() and p == Path("/config/policy.yaml"):
            companion = DEFAULT_FILE.with_name("registry-policy.yaml")
        if companion.is_file():
            try:
                windows = yaml.safe_load(companion.read_text(encoding="utf-8"))
            except (OSError, yaml.YAMLError) as e:
                raise PolicyError(companion, [str(e)]) from e
            if not isinstance(windows, dict) or set(windows) - {"entity_verification", "party_verification"}:
                raise PolicyError(companion, ["expected entity_verification and party_verification days"])
            data["validity_days"] = {**windows, **data["validity_days"]}
    problems = validate(data)
    if problems:
        raise PolicyError(p, problems)
    return Policy(version=str(data["version"]), data=data)


def from_dict(data: dict) -> Policy:
    """Build a policy in memory (tests, what-if)."""
    return Policy(version=str(data.get("version", "unversioned")), data=data)


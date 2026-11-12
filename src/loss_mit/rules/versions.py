from __future__ import annotations

from datetime import date
from decimal import Decimal

from .loader import NoRuleSet, RuleSetIndex, load_rule_sets
from .results import RuleSetRef


def _ref(rs) -> RuleSetRef:
    return RuleSetRef(investor=rs.investor, version=rs.version, effective_date=rs.effective_date.isoformat(),
                      verification_status=rs.verification.status)


def get_rule_version(investor: str, on_date, index: RuleSetIndex | None = None) -> RuleSetRef:
    if isinstance(on_date, str):
        on_date = date.fromisoformat(on_date)
    idx = index or load_rule_sets()
    return _ref(idx.in_effect(investor, on_date))


def get_regx_parameter(name: str, on_date=None, index: RuleSetIndex | None = None):
    idx = index or load_rule_sets()
    d = date.fromisoformat(on_date) if isinstance(on_date, str) else (on_date or date.today())
    rs = idx.in_effect("REGX", d)
    if name not in rs.parameters:
        raise KeyError(name)
    return rs.parameters[name]

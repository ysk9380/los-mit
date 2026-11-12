import json
from datetime import date

import pytest

from loss_mit.rules import NoRuleSet, get_regx_parameter, get_rule_version, load_rule_sets

from .factory import RULES, copy_rules, edit_json


def test_get_rule_version_for_each_investor():
    idx = load_rule_sets(RULES, use_cache=False)
    assert get_rule_version("FNMA", "2026-10-15", idx).version == "2026.01"
    assert get_rule_version("FHA", "2026-10-15", idx).version == "2025.12"
    assert get_rule_version("FHLMC", "2026-10-15", idx).version == "2026.02"


def test_before_every_version_raises():
    idx = load_rule_sets(RULES, use_cache=False)
    with pytest.raises(NoRuleSet):
        get_rule_version("FNMA", "2025-12-31", idx)


def test_effective_date_boundary():
    idx = load_rule_sets(RULES, use_cache=False)
    assert get_rule_version("FNMA", "2026-01-01", idx).version == "2026.01"
    with pytest.raises(NoRuleSet):
        get_rule_version("FNMA", "2025-12-31", idx)


def test_two_versions_select_by_date(tmp_path):
    def edit(d):
        raw = json.loads((d / "fnma_2026.01.json").read_text())
        raw["version"] = "2026.09"
        raw["effective_date"] = "2026-09-01"
        raw["parameters"]["repayment_plan_max_months"] = 9
        (d / "fnma_2026.09.json").write_text(json.dumps(raw))
    idx = load_rule_sets(copy_rules(tmp_path, edit), use_cache=False)
    assert get_rule_version("FNMA", "2026-08-31", idx).version == "2026.01"
    assert get_rule_version("FNMA", "2026-09-01", idx).version == "2026.09"
    assert idx.in_effect("FNMA", date(2026, 10, 1)).parameters["repayment_plan_max_months"] == 9
    assert idx.in_effect("FNMA", date(2026, 8, 1)).parameters["repayment_plan_max_months"] == 12


def test_regx_parameters_queryable():
    idx = load_rule_sets(RULES, use_cache=False)
    assert get_regx_parameter("acknowledgment_business_days", "2026-10-15", idx) == 5
    assert get_rule_version("REGX", "2026-10-15", idx).version == "2014-framework"
    with pytest.raises(KeyError):
        get_regx_parameter("no_such_parameter", "2026-10-15", idx)


def test_verification_status_reported_unverified():
    idx = load_rule_sets(RULES, use_cache=False)
    for inv in ("FNMA", "FHA", "FHLMC", "REGX"):
        assert get_rule_version(inv, "2026-10-15", idx).verification_status == "UNVERIFIED"

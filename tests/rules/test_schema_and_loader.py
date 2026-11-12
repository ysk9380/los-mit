import json
from decimal import Decimal

import pytest

from loss_mit.rules import RuleFileError, load_rule_sets
from loss_mit.rules.loader import load_file

from .factory import RULES, copy_rules, edit_json


def load_tmp(tmp_path, edit):
    d = copy_rules(tmp_path, edit)
    return load_rule_sets(d, use_cache=False)


def fnma(d):
    return d / "fnma_2026.01.json"


def test_valid_files_load():
    idx = load_rule_sets(RULES, use_cache=False)
    assert idx.investors() == ["FHA", "FHLMC", "FNMA", "REGX"]


def test_parameters_are_decimal_not_float():
    rs = load_file(RULES / "fnma_2026.01.json")
    assert all(isinstance(v, (Decimal, bool)) for v in rs.parameters.values())
    assert rs.parameters["flex_mod_rate_step"] == Decimal("0.00125")


@pytest.mark.parametrize("mutation,needle", [
    (lambda r: r.pop("effective_date"), "effective_date"),
    (lambda r: r.pop("version"), "version"),
    (lambda r: r.__setitem__("schema_version", 1), "schema_version"),
    (lambda r: r["rules"][0].pop("rule_id"), "rule_id"),
    (lambda r: r["rules"].append(dict(r["rules"][0])), "duplicate rule_id"),
    (lambda r: r["rules"][0].__setitem__("when", {"op": "system", "args": []}), "unknown operator"),
    (lambda r: r["options"]["FLEX_MOD"]["calc"].__setitem__("method", "magic"), "unknown method"),
    (lambda r: r["options"]["FLEX_MOD"]["calc"]["params"].__setitem__("base_rate", "nope"), "unknown parameter"),
    (lambda r: r["rules"][0].__setitem__("when", {"op": "gt", "args": [{"param": "missing_param"}, {"const": 1}]}), "unknown parameter"),
    (lambda r: r["evaluation_hierarchy"]["PERMANENT"].append("NOT_AN_OPTION"), "not defined in options"),
    (lambda r: r["options"]["FLEX_MOD"]["rules"].append("FNMA-NOPE-001"), "unknown rule"),
    (lambda r: r["rules"][0].pop("when"), "no `when`"),
])
def test_bad_file_rejected_naming_file_and_path(tmp_path, mutation, needle):
    d = copy_rules(tmp_path, lambda d: edit_json(fnma(d), mutation))
    with pytest.raises(RuleFileError) as e:
        load_rule_sets(d, use_cache=False)
    assert "fnma_2026.01.json" in str(e.value)
    assert needle in str(e.value)


def test_invalid_json_rejected(tmp_path):
    d = copy_rules(tmp_path, lambda d: fnma(d).write_text("{not json"))
    with pytest.raises(RuleFileError, match="invalid JSON"):
        load_rule_sets(d, use_cache=False)


def test_same_investor_same_effective_date_rejected(tmp_path):
    def edit(d):
        raw = json.loads(fnma(d).read_text())
        raw["version"] = "2026.01-copy"
        (d / "fnma_copy.json").write_text(json.dumps(raw))
    d = copy_rules(tmp_path, edit)
    with pytest.raises(RuleFileError, match="duplicate"):
        load_rule_sets(d, use_cache=False)

"""A changed number in a rules file changes the next result. No code is touched."""
from decimal import Decimal

from loss_mit.rules import compute_terms, evaluate_eligibility, load_rule_sets

from .factory import copy_rules, edit_json
from .support import prior_for


def idx_with(tmp_path, file, change):
    return load_rule_sets(copy_rules(tmp_path, lambda d: edit_json(d / file, change)), use_cache=False)


def test_repayment_percentage_changes_the_plan(tmp_path, snap, answers):
    cid = "LM-2026-00002"
    s = snap(cid)
    p = prior_for(answers, cid, s)
    base = load_rule_sets(copy_rules(tmp_path / "a" if (tmp_path / "a").mkdir() is None else tmp_path), use_cache=False)
    before = compute_terms(s, "REPAYMENT_PLAN", base, p, investor="FNMA").value("plan_months")
    (tmp_path / "b").mkdir()
    changed = idx_with(tmp_path / "b", "fnma_2026.01.json",
                       lambda r: r["parameters"].__setitem__("repayment_plan_max_payment_pct_of_contractual", 1.2))
    after = compute_terms(s, "REPAYMENT_PLAN", changed, p, investor="FNMA")
    assert after.value("plan_months") > before
    assert after.rule_set.version == "2026.01"


def test_flex_target_changes_rate_and_payment(tmp_path, snap, answers):
    cid = "LM-2026-00080"  # high MTMLTV flex mod; rate steps down toward the target
    s = snap(cid)
    p = prior_for(answers, cid, s)
    (tmp_path / "a").mkdir()
    base = load_rule_sets(copy_rules(tmp_path / "a"), use_cache=False)
    before = compute_terms(s, "FLEX_MOD", base, p, investor="FNMA")
    (tmp_path / "b").mkdir()
    changed = idx_with(tmp_path / "b", "fnma_2026.01.json",
                       lambda r: r["parameters"].__setitem__("flex_mod_target_pi_reduction", 0.6))
    after = compute_terms(s, "FLEX_MOD", changed, p, investor="FNMA")
    assert after.value("modified_rate") <= before.value("modified_rate")
    assert after.value("post_mod_pi") != before.value("post_mod_pi") or after.value("modified_rate") != before.value("modified_rate")


def test_limit_change_flips_eligibility(tmp_path, snap, answers):
    cid = "LM-2026-00002"  # 3 months past due
    s = snap(cid)
    p = prior_for(answers, cid, s)
    (tmp_path / "a").mkdir()
    base = load_rule_sets(copy_rules(tmp_path / "a"), use_cache=False)
    elig = {o.option: o.eligible for o in evaluate_eligibility(s, "FNMA", p, base).options}
    assert elig["PAYMENT_DEFERRAL"] is True
    (tmp_path / "b").mkdir()
    changed = idx_with(tmp_path / "b", "fnma_2026.01.json",
                       lambda r: r["parameters"].__setitem__("payment_deferral_min_months_past_due", 4))
    elig2 = {o.option: o.eligible for o in evaluate_eligibility(s, "FNMA", p, changed).options}
    assert elig2["PAYMENT_DEFERRAL"] is False


def test_fha_value_change_changes_partial_claim(tmp_path, snap, answers):
    cid = "LM-2026-00066"
    s = snap(cid)
    p = prior_for(answers, cid, s)
    (tmp_path / "a").mkdir()
    base = load_rule_sets(copy_rules(tmp_path / "a"), use_cache=False)
    before = compute_terms(s, "FHA_MOD_PARTIAL_CLAIM", base, p, investor="FHA")
    (tmp_path / "b").mkdir()
    changed = idx_with(tmp_path / "b", "fha_2025.12.json",
                       lambda r: r["parameters"].__setitem__("fha_target_pi_reduction", 0.15))
    after = compute_terms(s, "FHA_MOD_PARTIAL_CLAIM", changed, p, investor="FHA")
    assert after.value("partial_claim_amount") < before.value("partial_claim_amount")

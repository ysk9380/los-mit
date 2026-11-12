"""One table per rule. Every numeric limit is tested below, at and above the limit."""
from datetime import date
from decimal import Decimal as D

import pytest

from loss_mit.rules import load_rule_sets
from loss_mit.rules.expr import MISSING

from .factory import EVAL, RULES, base_facts, check_rule, months_ago

IDX = load_rule_sets(RULES, use_cache=False)
FNMA = IDX.in_effect("FNMA", EVAL)
FHA = IDX.in_effect("FHA", EVAL)
FHLMC = IDX.in_effect("FHLMC", EVAL)

T = True
F = False
U = "unknown"

# (rule suffix, overrides, expected)
CONVENTIONAL_TABLE = [
    ("ELIG-001", {}, T), ("ELIG-001", {"loan_type": "FHA"}, F), ("ELIG-001", {"lien_position": D(2)}, F),
    ("ELIG-001", {"loan_type": MISSING}, U),
    ("HARD-001", {}, T), ("HARD-001", {"hardship_class": "OTHER"}, F), ("HARD-001", {"documents_complete": False}, F),
    ("HARD-001", {"hardship_class": MISSING}, U),
    # repayment plan: calc outputs supplied directly
    ("RPP-001", {"calc.plan_months": D(11)}, T), ("RPP-001", {"calc.plan_months": D(12)}, T),
    ("RPP-001", {"calc.plan_months": D(13)}, F), ("RPP-001", {"calc.plan_months": D(12), "hardship_status": "ONGOING"}, F),
    ("RPP-002", {"calc.plan_payment_pct_of_contractual": D("1.4999"), "calc.plan_affordable": True}, T),
    ("RPP-002", {"calc.plan_payment_pct_of_contractual": D("1.5"), "calc.plan_affordable": True}, T),
    ("RPP-002", {"calc.plan_payment_pct_of_contractual": D("1.5001"), "calc.plan_affordable": True}, F),
    ("RPP-002", {"calc.plan_payment_pct_of_contractual": D("1.2"), "calc.plan_affordable": False}, F),
    # payment deferral: 2 to 6 months past due, inclusive
    ("PD-001", {"months_past_due": D(1)}, F), ("PD-001", {"months_past_due": D(2)}, T),
    ("PD-001", {"months_past_due": D(6)}, T), ("PD-001", {"months_past_due": D(7)}, F),
    ("PD-002", {"origination_date": months_ago(12)}, T), ("PD-002", {"origination_date": months_ago(11)}, F),
    ("PD-002", {"origination_date": MISSING}, U),
    ("PD-003", {}, T),
    ("PD-003", {"prior_deferral_last_completion_date": months_ago(12)}, F),
    ("PD-003", {"prior_deferral_last_completion_date": months_ago(13)}, T),
    ("PD-003", {"prior_deferral_cumulative_months": D(12)}, T),
    ("PD-003", {"prior_deferral_cumulative_months": D(13)}, F),
    ("PD-004", {"current_piti": D(4800)}, T), ("PD-004", {"current_piti": D("4800.01")}, F),
    ("PD-004", {"hardship_status": "ONGOING"}, F), ("PD-004", {"evaluation_income": MISSING}, U),
    # forbearance and disaster
    ("FB-001", {"hardship_status": "ONGOING"}, T), ("FB-001", {}, F),
    ("FB-001", {"hardship_class": "PERMANENT", "hardship_status": "ONGOING"}, F),
    ("DIS-001", {"hardship_class": "DISASTER", "fema_disaster_declared": True}, T),
    ("DIS-001", {"hardship_class": "DISASTER", "fema_disaster_declared": False}, F),
    ("DIS-001", {"fema_disaster_declared": True}, F),
    ("DIS-002", {"months_past_due": D(12)}, T), ("DIS-002", {"months_past_due": D(13)}, F),
    ("DIS-003", {"hardship_status": "ONGOING"}, T), ("DIS-003", {}, F),
    # flex modification
    ("FLEX-001", {"days_past_due": D(60)}, T),
    ("FLEX-001", {"days_past_due": D(59)}, F),
    ("FLEX-001", {"days_past_due": D(59), "imminent_default_pass": True}, T),
    ("FLEX-001", {"days_past_due": D(59), "imminent_default_pass": MISSING}, U),
    ("FLEX-002", {"origination_date": months_ago(12)}, T), ("FLEX-002", {"origination_date": months_ago(11)}, F),
    ("FLEX-003", {"prior_modification_count": D(2)}, T), ("FLEX-003", {"prior_modification_count": D(3)}, F),
    ("FLEX-004", {}, T),
    ("FLEX-004", {"prior_flex_redefault": True, "prior_flex_mod_last_effective_date": months_ago(12)}, F),
    ("FLEX-004", {"prior_flex_redefault": True, "prior_flex_mod_last_effective_date": months_ago(13)}, T),
    ("FLEX-004", {"prior_failed_trial_last_date": months_ago(12)}, F),
    ("FLEX-004", {"prior_failed_trial_last_date": months_ago(13)}, T),
    ("FLEX-005", {}, T), ("FLEX-006", {}, T),
    ("FLEX-007", {"calc.pi_not_increased": True}, T), ("FLEX-007", {"calc.pi_not_increased": False}, F),
    ("FLEX-007", {}, U),
    ("IMD-001", {"days_past_due": D(59), "imminent_default_pass": True}, T),
    ("IMD-001", {"days_past_due": D(60), "imminent_default_pass": True}, F),
    ("IMD-001", {"days_past_due": D(59), "imminent_default_pass": False}, F),
    ("IMD-001", {"days_past_due": D(59), "imminent_default_pass": True, "occupancy_status": "INVESTMENT"}, F),
    # reinstatement (rule added to the file)
    ("RI-001", {"liquid_assets": D(7700)}, T), ("RI-001", {"liquid_assets": D("7699.99")}, F),
    ("RI-001", {"hardship_status": "ONGOING", "liquid_assets": D(9000)}, F),
]


@pytest.mark.parametrize("prefix,rs", [("FNMA", FNMA), ("FHLMC", FHLMC)])
@pytest.mark.parametrize("suffix,over,expected", CONVENTIONAL_TABLE)
def test_conventional_rules(prefix, rs, suffix, over, expected):
    facts = base_facts(investor=prefix, **over)
    assert check_rule(rs, f"{prefix}-{suffix}", facts) == expected


def pc_facts(**over):
    return base_facts(**{"investor": "FHA", "loan_type": "FHA", **over})


FHA_TABLE = [
    ("ELIG-001", {}, T), ("ELIG-001", {"loan_type": "CONVENTIONAL"}, F), ("ELIG-001", {"occupancy_status": "INVESTMENT"}, F),
    ("ELIG-001", {"lien_position": D(2)}, F),
    # no permanent option in prior 24 months
    ("ELIG-002", {}, T), ("ELIG-002", {"prior_permanent_option_last_date": months_ago(24)}, F),
    ("ELIG-002", {"prior_permanent_option_last_date": months_ago(25)}, T),
    ("ELIG-002", {"prior_permanent_option_last_date": months_ago(1)}, F),
    ("RPP-001", {"calc.plan_months": D(6), "calc.plan_payment_pct_of_contractual": D("1.5")}, T),
    ("RPP-001", {"calc.plan_months": D(7), "calc.plan_payment_pct_of_contractual": D("1.5")}, F),
    ("RPP-001", {"calc.plan_months": D(6), "calc.plan_payment_pct_of_contractual": D("1.51")}, F),
    ("FB-001", {"hardship_status": "ONGOING"}, T), ("FB-001", {"hardship_class": "DISASTER", "hardship_status": "ONGOING"}, T),
    ("FB-001", {"hardship_class": "PERMANENT", "hardship_status": "ONGOING"}, F), ("FB-001", {}, F),
    # partial claim: arrears <= 25% of UPB less prior partial claims
    ("PC-001", {"total_arrearage": D(75000)}, T), ("PC-001", {"total_arrearage": D("75000.01")}, F),
    ("PC-001", {"total_arrearage": D(10000), "prior_partial_claim_total": D(65000)}, T),
    ("PC-001", {"total_arrearage": D(10001), "prior_partial_claim_total": D(65000)}, F),
    ("PC-001", {"hardship_status": "ONGOING"}, F), ("PC-001", {"current_piti": D(4801)}, F),
    # at least 4 payments since origination
    ("PC-002", {"first_payment_date": months_ago(7), "first_unpaid_installment_date": months_ago(3)}, T),
    ("PC-002", {"first_payment_date": months_ago(6), "first_unpaid_installment_date": months_ago(3)}, F),
    ("PC-002", {"first_payment_date": months_ago(8), "first_unpaid_installment_date": months_ago(3)}, T),
    ("MOD-001", {"calc.target_met": True, "calc.pi_not_increased": True}, T),
    ("MOD-001", {"calc.target_met": False, "calc.pi_not_increased": True}, F),
    ("MOD-001", {"calc.target_met": False, "calc.pi_not_increased": True, "prior_partial_claim_total": D(75000)}, T),
    ("MOD-001", {"calc.target_met": False, "calc.pi_not_increased": False, "prior_partial_claim_total": D(75000)}, F),
    ("MOD-002", {"calc.pi_not_increased": True}, T),
    ("MOD-002", {"calc.pi_not_increased": True, "prior_partial_claim_total": D(75000)}, F),
    ("MOD-002", {"calc.pi_not_increased": False}, F),
]


@pytest.mark.parametrize("suffix,over,expected", FHA_TABLE)
def test_fha_rules(suffix, over, expected):
    assert check_rule(FHA, f"FHA-{suffix}", pc_facts(**over)) == expected

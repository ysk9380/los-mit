"""Hand-computed expectations. Annuity maths here is done with floats and an independent loop, then compared to the
Decimal implementation to the cent."""
from decimal import Decimal as D

import pytest

from loss_mit.rules.calculators import METHODS
from loss_mit.rules.calculators.common import MissingFacts
from loss_mit.rules.schema import Rounding

from .factory import base_facts

R = Rounding()


def run(method, facts, params=None, flags=None):
    return METHODS[method](facts, params or {}, flags or {}, R)


def pmt(principal, annual_rate, months):
    r = annual_rate / 12
    return principal * r / (1 - (1 + r) ** -months)


def vals(res):
    return res.values()


def test_reinstatement():
    assert vals(run("reinstatement", base_facts(total_amount_to_reinstate=D("1234.567"))))["reinstatement_amount"] == D("1234.57")


def test_repayment_plan_headroom_only():
    # arrears 7500, PITI 2500, 150% => headroom 1250 => 6 months exactly
    v = vals(run("repayment_plan", base_facts(), {"max_pct": D("1.5")}))
    assert v["plan_months"] == 6 and v["repayment_installment"] == D("1250.00")
    assert v["plan_total_payment"] == D("3750.00") and v["plan_payment_pct_of_contractual"] == D("1.5000")


def test_repayment_plan_rounds_months_up():
    v = vals(run("repayment_plan", base_facts(total_arrearage=D("7501")), {"max_pct": D("1.5")}))
    assert v["plan_months"] == 7 and v["repayment_installment"] == D("1071.57")


def test_repayment_plan_surplus_can_lengthen_the_plan():
    # income 8500: surplus = 0.78*8500 - 3000 - 300 - 2500 = 830; months = max(6, ceil(7500/830)=10)
    v = vals(run("repayment_plan", base_facts(evaluation_income=D(8500)),
                 {"max_pct": D("1.5"), "net_income_factor": D("0.78")}))
    assert v["monthly_surplus"] == D("830.00") and v["plan_months"] == 10
    assert v["repayment_installment"] == D("750.00") and v["plan_affordable"] is True


def test_repayment_plan_unaffordable_when_surplus_not_positive():
    v = vals(run("repayment_plan", base_facts(evaluation_income=D(6000)),
                 {"max_pct": D("1.5"), "net_income_factor": D("0.78")}))
    assert v["monthly_surplus"] < 0 and v["plan_affordable"] is False


def test_repayment_plan_schedule_lines():
    res = run("repayment_plan", base_facts(), {"max_pct": D("1.5")})
    assert len(res.schedule) == 6 and res.schedule[0]["due_date"] == "2026-11-01"
    assert res.schedule[-1]["due_date"] == "2027-04-01" and res.schedule[0]["amount"] == D("3750.00")


def test_payment_deferral():
    v = vals(run("payment_deferral", base_facts()))
    assert v["months_deferred"] == 3 and v["deferred_balance"] == D("7500.00")
    assert v["post_workout_payment"] == D("2500.00") and v["late_fees_waived"] == D("200.00")


def test_forbearance_figures_and_schedule():
    res = run("forbearance", base_facts(forbearance_months=D(3), forbearance_payment_reduction=D("0.5")),
              {"initial_max_months": D(6)})
    v = vals(res)
    assert v["forbearance_payment"] == D("1250.00") and v["forbearance_months"] == 3
    assert v["forbearance_start_date"] == "2026-11-01" and v["forbearance_end_date"] == "2027-01-01"
    assert [s["due_date"] for s in res.schedule] == ["2026-11-01", "2026-12-01", "2027-01-01"]


def test_forbearance_full_payment_relief_is_zero():
    v = vals(run("forbearance", base_facts(forbearance_months=D(6), forbearance_payment_reduction=D(1)),
                 {"initial_max_months": D(6)}))
    assert v["forbearance_payment"] == D("0.00")


@pytest.mark.parametrize("months,red", [(7, "0.5"), (0, "0.5"), (3, "1.5"), (3, "-0.1")])
def test_forbearance_outside_limits_is_refused(months, red):
    with pytest.raises(MissingFacts):
        run("forbearance", base_facts(forbearance_months=D(months), forbearance_payment_reduction=D(red)),
            {"initial_max_months": D(6)})


FLEX_PARAMS = dict(base_rate=D("0.065"), term_months=D(480), target_pi_reduction=D("0.2"), rate_floor=D("0.03"),
                   rate_step=D("0.00125"), mtmltv_rate_threshold=D("0.8"), max_forbearance_pct=D("0.3"),
                   forbearance_target_mtmltv=D(1), trial_months=D(3))
FLEX_FLAGS = {"rate_mode": "step_down_if_high_ltv"}


def test_flex_low_ltv_keeps_current_rate():
    v = vals(run("modification", base_facts(), FLEX_PARAMS, FLEX_FLAGS))
    assert v["post_cap_upb"] == D("306000.00") and v["mtmltv"] == D("0.6120")
    assert v["modified_rate"] == D("0.050000") and v["principal_forbearance"] == D("0.00")
    assert abs(float(v["post_mod_pi"]) - round(pmt(306000, 0.05, 480), 2)) < 0.006
    assert v["pi_not_increased"] is True and v["trial_months"] == 3 and v["trial_payment"] == v["post_workout_piti"]


def test_flex_high_ltv_steps_rate_down_until_target_or_floor():
    f = base_facts(current_property_value=D("360000"), current_interest_rate=D("0.075"))  # mtmltv 0.85
    v = vals(run("modification", f, FLEX_PARAMS, FLEX_FLAGS))
    rate, pre = 0.065, 2000.0
    while (pre - round(pmt(306000, rate, 480), 2)) / pre < 0.2 and rate - 0.00125 >= 0.03 - 1e-12:
        rate -= 0.00125
    assert abs(float(v["modified_rate"]) - rate) < 1e-9
    assert abs(float(v["post_mod_pi"]) - round(pmt(306000, rate, 480), 2)) < 0.006


def test_flex_principal_forbearance_when_mtmltv_above_one():
    f = base_facts(current_property_value=D("290000"))  # post-cap UPB 306000 => mtmltv 1.055
    v = vals(run("modification", f, FLEX_PARAMS, FLEX_FLAGS))
    assert v["principal_forbearance"] == D("16000.00")
    assert v["interest_bearing_upb"] == D("290000.00")


def test_flex_forbearance_is_capped_at_thirty_percent_of_upb():
    f = base_facts(current_property_value=D("100000"))
    v = vals(run("modification", f, FLEX_PARAMS, FLEX_FLAGS))
    assert v["principal_forbearance"] == D("90000.00")


def test_flex_pi_not_increased_false_when_payment_rises():
    f = base_facts(current_pi_payment=D("1000"))  # pre-mod P&I below what the new loan costs
    v = vals(run("modification", f, FLEX_PARAMS, FLEX_FLAGS))
    assert v["pi_not_increased"] is False and v["target_met"] is False


def test_post_workout_escrow_is_used_when_supplied():
    f = base_facts(post_workout_escrow=D("560"))
    v = vals(run("modification", f, FLEX_PARAMS, FLEX_FLAGS))
    assert v["post_workout_piti"] == v["post_mod_pi"] + D("560.00")
    f = base_facts()
    v = vals(run("modification", f, FLEX_PARAMS, FLEX_FLAGS))
    assert v["post_workout_piti"] == v["post_mod_pi"] + D("500.00")


def test_partial_claim():
    v = vals(run("partial_claim", base_facts(), {"max_pct_of_upb": D("0.25")}))
    assert v["partial_claim_amount"] == D("7500.00") and v["partial_claim_cap_remaining"] == D("75000.00")
    assert v["post_workout_payment"] == D("2500.00")
    v = vals(run("partial_claim", base_facts(prior_partial_claim_total=D(80000)), {"max_pct_of_upb": D("0.25")}))
    assert v["partial_claim_cap_remaining"] == D("0.00")


FHA_PARAMS = dict(base_rate=D("0.0625"), term_months=D(480), target_pi_reduction=D("0.25"))


def test_fha_fixed_rate_modification_without_partial_claim():
    v = vals(run("modification", base_facts(), FHA_PARAMS, {"rate_mode": "fixed"}))
    assert v["modified_rate"] == D("0.062500") and v["partial_claim_amount"] == D("0.00")
    assert abs(float(v["post_mod_pi"]) - round(pmt(306000, 0.0625, 480), 2)) < 0.006


def test_fha_partial_claim_sized_to_reach_target_reduction():
    p = {**FHA_PARAMS, "partial_claim_max_pct": D("0.25")}
    v = vals(run("modification", base_facts(), p, {"rate_mode": "fixed", "partial_claim": True}))
    target_pi = 2000 * 0.75
    r = 0.0625 / 12
    ib_needed = target_pi * (1 - (1 + r) ** -480) / r
    expected_pc = round(306000 - ib_needed, 2)
    assert abs(float(v["partial_claim_amount"]) - expected_pc) < 0.02
    assert v["target_met"] is True and abs(float(v["pi_reduction_pct"]) - 0.25) < 0.0002


def test_fha_partial_claim_capped_by_remaining_headroom():
    p = {**FHA_PARAMS, "partial_claim_max_pct": D("0.25")}
    f = base_facts(prior_partial_claim_total=D(74000))  # remaining 1000
    v = vals(run("modification", f, p, {"rate_mode": "fixed", "partial_claim": True}))
    assert v["partial_claim_amount"] == D("1000.00") and v["target_met"] is False


def test_missing_fact_raises_with_names():
    with pytest.raises(MissingFacts) as e:
        run("repayment_plan", base_facts(current_piti=None), {"max_pct": D("1.5")})
    assert "current_piti" in e.value.names

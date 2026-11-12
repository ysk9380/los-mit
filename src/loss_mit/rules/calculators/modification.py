"""Modification waterfall (FNMA-FLEX-005/006 text, FHA-MOD-001/002 text).

Step 1 capitalise mod_capitalizable_amount. Step 2 set the rate. Step 3 set the term. Step 4 principal forbearance
if MTMLTV is above the target. Optional partial claim up to the cap to reach the target P&I reduction (FHA).

flags.rate_mode: "step_down_if_high_ltv" (keep the current rate unless MTMLTV >= threshold, then cap at the base rate
and step down until the P&I target is met or the floor is reached) or "fixed" (rate = base_rate).
flags.partial_claim: true to allow a partial claim.
"""
from decimal import Decimal

from .common import Calc
from .money import amortised_payment, principal_for_payment

ZERO = Decimal(0)


def run(facts, p, flags, rounding):
    c = Calc(facts, rounding)
    x = c.need("current_upb", "mod_capitalizable_amount", "current_property_value", "current_interest_rate",
               "current_pi_payment", "monthly_escrow_payment", "monthly_mi_premium", "prior_partial_claim_total")
    upb, cap = x["current_upb"], x["mod_capitalizable_amount"]
    value, cur_rate, pre_pi = x["current_property_value"], x["current_interest_rate"], x["current_pi_payment"]
    term = int(p["term_months"])
    target = p["target_pi_reduction"]
    post_cap_upb = upb + cap
    mtmltv = post_cap_upb / value

    # Step 4: principal forbearance (only if the file defines it)
    forb = ZERO
    if "forbearance_target_mtmltv" in p and mtmltv > p["forbearance_target_mtmltv"]:
        want = post_cap_upb - p["forbearance_target_mtmltv"] * value
        forb = c.money(min(want, p["max_forbearance_pct"] * upb))
    # partial claim headroom (FHA)
    pc = ZERO
    pc_remaining = ZERO
    if flags.get("partial_claim"):
        pc_remaining = max(ZERO, c.money(p["partial_claim_max_pct"] * upb) - x["prior_partial_claim_total"])

    def pi_for(rate, pc_amt):
        return c.money(amortised_payment(post_cap_upb - forb - pc_amt, rate, term))

    mode = flags.get("rate_mode", "fixed")
    if mode == "fixed":
        rate = p["base_rate"]
    else:
        rate = cur_rate
        if mtmltv >= p["mtmltv_rate_threshold"]:
            rate = min(cur_rate, p["base_rate"])
            while (pre_pi - pi_for(rate, ZERO)) / pre_pi < target and rate - p["rate_step"] >= p["rate_floor"]:
                rate = rate - p["rate_step"]
    if flags.get("partial_claim") and pc_remaining > 0:
        target_pi = pre_pi * (1 - target)
        upb_needed = principal_for_payment(target_pi, rate, term)
        need_pc = max(ZERO, post_cap_upb - forb - upb_needed)
        pc = c.money(min(need_pc, pc_remaining))
    ib_upb = post_cap_upb - forb - pc
    post_pi = pi_for(rate, pc)
    reduction = ((pre_pi - post_pi) / pre_pi).quantize(Decimal("0.0001"))
    escrow = facts.get("post_workout_escrow")
    escrow_used = x["monthly_escrow_payment"] if escrow in (None,) or not isinstance(escrow, Decimal) else escrow
    piti = c.money(post_pi + escrow_used + x["monthly_mi_premium"])

    c.out("capitalized_amount", c.money(cap), "USD", "capitalized_amount = mod_capitalizable_amount",
          {"mod_capitalizable_amount": cap})
    c.out("post_cap_upb", c.money(post_cap_upb), "USD", "current_upb + capitalized_amount",
          {"current_upb": upb, "capitalized_amount": cap})
    c.out("mtmltv", mtmltv.quantize(Decimal("0.0001")), "ratio", "post_cap_upb / current_property_value",
          {"post_cap_upb": post_cap_upb, "current_property_value": value})
    c.out("modified_rate", c.rate(rate), "rate", "rate per rate_mode " + mode,
          {"current_interest_rate": cur_rate, "base_rate": p["base_rate"]})
    c.out("modified_term_months", term, "months", "term_months", {"term_months": term})
    c.out("principal_forbearance", c.money(forb), "USD",
          "min(post_cap_upb - target_mtmltv * value, max_forbearance_pct * current_upb) when mtmltv > target",
          {"post_cap_upb": post_cap_upb, "current_property_value": value})
    c.out("partial_claim_amount", c.money(pc), "USD", "amount needed to reach target P&I, capped at remaining cap",
          {"partial_claim_cap_remaining": pc_remaining, "target_pi_reduction": target})
    c.out("partial_claim_cap_remaining", c.money(pc_remaining), "USD",
          "partial_claim_max_pct * current_upb - prior_partial_claim_total",
          {"current_upb": upb, "prior_partial_claim_total": x["prior_partial_claim_total"]})
    c.out("interest_bearing_upb", c.money(ib_upb), "USD", "post_cap_upb - principal_forbearance - partial_claim_amount",
          {"post_cap_upb": post_cap_upb, "principal_forbearance": forb, "partial_claim_amount": pc})
    c.out("pre_mod_pi", c.money(pre_pi), "USD", "current_pi_payment", {"current_pi_payment": pre_pi})
    c.out("post_mod_pi", post_pi, "USD", "amortised payment on interest_bearing_upb at modified_rate over term",
          {"interest_bearing_upb": ib_upb, "modified_rate": rate, "term_months": term})
    c.out("pi_reduction_pct", reduction, "ratio", "(pre_mod_pi - post_mod_pi) / pre_mod_pi",
          {"pre_mod_pi": pre_pi, "post_mod_pi": post_pi})
    c.out("target_met", reduction >= target, "bool", "pi_reduction_pct >= target_pi_reduction",
          {"pi_reduction_pct": reduction, "target_pi_reduction": target})
    c.out("pi_not_increased", post_pi <= pre_pi, "bool", "post_mod_pi <= pre_mod_pi",
          {"post_mod_pi": post_pi, "pre_mod_pi": pre_pi})
    c.out("post_workout_piti", piti, "USD", "post_mod_pi + escrow + monthly_mi_premium (escrow held flat unless supplied)",
          {"post_mod_pi": post_pi, "escrow": escrow_used, "monthly_mi_premium": x["monthly_mi_premium"]})
    if "trial_months" in p:
        c.out("trial_months", int(p["trial_months"]), "months", "trial_months", {"trial_months": p["trial_months"]})
        c.out("trial_payment", piti, "USD", "trial payment equals the first modified PITI", {"post_workout_piti": piti})
    return c.res

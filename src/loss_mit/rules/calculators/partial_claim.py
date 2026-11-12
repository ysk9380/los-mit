"""FHA standalone partial claim: arrears become a subordinate zero-interest claim; the payment resumes unchanged."""
from decimal import Decimal

from .common import Calc


def run(facts, p, flags, rounding):
    c = Calc(facts, rounding)
    x = c.need("total_arrearage", "current_piti", "current_upb", "prior_partial_claim_total")
    cap_total = c.money(x["current_upb"] * p["max_pct_of_upb"])
    remaining = max(Decimal(0), cap_total - x["prior_partial_claim_total"])
    c.out("partial_claim_amount", c.money(x["total_arrearage"]), "USD", "partial_claim_amount = total_arrearage",
          {"total_arrearage": x["total_arrearage"]})
    c.out("partial_claim_cap_remaining", c.money(remaining), "USD",
          "max_pct_of_upb * current_upb - prior_partial_claim_total (not below 0)",
          {"max_pct_of_upb": p["max_pct_of_upb"], "current_upb": x["current_upb"],
           "prior_partial_claim_total": x["prior_partial_claim_total"]})
    c.out("post_workout_payment", c.money(x["current_piti"]), "USD", "payment resumes unchanged: current_piti",
          {"current_piti": x["current_piti"]})
    return c.res

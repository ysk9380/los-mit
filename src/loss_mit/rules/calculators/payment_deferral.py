from .common import Calc


def run(facts, p, flags, rounding):
    c = Calc(facts, rounding)
    x = c.need("months_past_due", "total_arrearage", "current_piti", "accrued_late_fees")
    c.out("months_deferred", x["months_past_due"], "months", "months_deferred = months_past_due",
          {"months_past_due": x["months_past_due"]})
    c.out("deferred_balance", c.money(x["total_arrearage"]), "USD", "deferred_balance = total_arrearage (non-interest-bearing)",
          {"total_arrearage": x["total_arrearage"]})
    c.out("post_workout_payment", c.money(x["current_piti"]), "USD", "payment is unchanged: current_piti",
          {"current_piti": x["current_piti"]})
    c.out("late_fees_waived", c.money(x["accrued_late_fees"]), "USD", "late fees waived = accrued_late_fees",
          {"accrued_late_fees": x["accrued_late_fees"]})
    return c.res

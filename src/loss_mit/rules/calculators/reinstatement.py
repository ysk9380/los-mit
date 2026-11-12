from .common import Calc


def run(facts, p, flags, rounding) -> "CalcResult":  # noqa: F821
    c = Calc(facts, rounding)
    x = c.need("total_amount_to_reinstate")
    c.out("reinstatement_amount", c.money(x["total_amount_to_reinstate"]), "USD",
          "reinstatement_amount = total_amount_to_reinstate", x)
    return c.res

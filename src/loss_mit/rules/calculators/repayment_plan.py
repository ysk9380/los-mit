"""Repayment plan.

Months = the smallest whole number that (a) keeps the plan payment at or under max_pct of PITI and (b) keeps the
instalment within monthly surplus. Surplus = net_income_factor * evaluation_income - living expenses - other debt
payments - PITI. net_income_factor is a calibrated parameter (gap register), not stated in the supplied rule files.
"""
from decimal import ROUND_CEILING, Decimal

from ..expr import add_months
from .common import Calc, MissingFacts, first_of_next_month


def _ceil(x: Decimal) -> int:
    return int(x.to_integral_value(rounding=ROUND_CEILING))


def run(facts, p, flags, rounding):
    c = Calc(facts, rounding)
    x = c.need("total_arrearage", "current_piti", "evaluation_date")
    arrears, piti = x["total_arrearage"], x["current_piti"]
    max_pct = p["max_pct"]
    headroom = (max_pct - 1) * piti
    if headroom <= 0:
        raise MissingFacts([], "no payment headroom under the percentage limit")
    months = max(1, _ceil(arrears / headroom)) if arrears > 0 else 1
    inp = {"total_arrearage": arrears, "current_piti": piti, "max_pct": max_pct}

    surplus = None
    affordable = True
    if "net_income_factor" in p:
        s = c.need("evaluation_income", "monthly_living_expenses", "monthly_other_debt_payments")
        surplus = c.money(p["net_income_factor"] * s["evaluation_income"] - s["monthly_living_expenses"]
                          - s["monthly_other_debt_payments"] - piti)
        c.out("monthly_surplus", surplus, "USD",
              "net_income_factor * evaluation_income - monthly_living_expenses - monthly_other_debt_payments - current_piti",
              {"net_income_factor": p["net_income_factor"], **s, "current_piti": piti})
        if surplus > 0 and arrears > 0:
            months = max(months, _ceil(arrears / surplus))
        affordable = surplus > 0
    installment = c.money(arrears / months)
    payment = c.money(piti + installment)
    c.out("plan_months", months, "months",
          "max(ceil(total_arrearage / ((max_pct - 1) * current_piti)), ceil(total_arrearage / monthly_surplus))",
          {**inp, "monthly_surplus": surplus})
    c.out("plan_affordable", affordable and (surplus is None or installment <= surplus), "bool",
          "monthly_surplus > 0 and repayment_installment <= monthly_surplus",
          {"monthly_surplus": surplus, "repayment_installment": installment})
    c.out("repayment_installment", installment, "USD", "total_arrearage / plan_months", {**inp, "plan_months": months})
    c.out("plan_total_payment", payment, "USD", "current_piti + repayment_installment",
          {"current_piti": piti, "repayment_installment": installment})
    c.out("plan_payment_pct_of_contractual", (payment / piti).quantize(Decimal("0.0001")), "ratio",
          "plan_total_payment / current_piti", {"plan_total_payment": payment, "current_piti": piti})
    c.out("arrears_repaid", c.money(arrears), "USD", "total_arrearage", {"total_arrearage": arrears})
    start = first_of_next_month(x["evaluation_date"])
    for i in range(months):
        c.res.schedule.append({"number": i + 1, "due_date": add_months(start, i).isoformat(),
                               "amount": payment, "component": "plan_payment"})
    return c.res

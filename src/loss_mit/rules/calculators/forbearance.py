"""Forbearance. Months and the payment reduction are servicer-selected plan choices (gap register); the method
checks them against the rule file's maximums."""
from decimal import Decimal

from ..expr import add_months
from .common import Calc, MissingFacts, first_of_next_month


def run(facts, p, flags, rounding):
    c = Calc(facts, rounding)
    x = c.need("current_piti", "evaluation_date", "forbearance_months", "forbearance_payment_reduction")
    months = int(x["forbearance_months"])
    red = x["forbearance_payment_reduction"]
    if months < 1 or months > p["initial_max_months"]:
        raise MissingFacts([], f"forbearance_months {months} is outside 1..{p['initial_max_months']}")
    if red < 0 or red > 1:
        raise MissingFacts([], "forbearance_payment_reduction must be between 0 and 1")
    pay = c.money(x["current_piti"] * (1 - red))
    start = first_of_next_month(x["evaluation_date"])
    end = add_months(start, months - 1)
    c.out("forbearance_months", months, "months", "forbearance_months (plan choice, checked <= initial_max_months)",
          {"forbearance_months": months, "initial_max_months": p["initial_max_months"]})
    c.out("forbearance_payment", pay, "USD", "current_piti * (1 - forbearance_payment_reduction)",
          {"current_piti": x["current_piti"], "forbearance_payment_reduction": red})
    c.out("forbearance_start_date", start.isoformat(), "date", "first day of the month after evaluation_date",
          {"evaluation_date": x["evaluation_date"]})
    c.out("forbearance_end_date", end.isoformat(), "date", "start + (months - 1) months",
          {"start": start, "months": months})
    for i in range(months):
        c.res.schedule.append({"number": i + 1, "due_date": add_months(start, i).isoformat(),
                               "amount": pay, "component": "forbearance_payment"})
    return c.res

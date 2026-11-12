"""Compare the borrower's typed statement with the case record (spec 004, research R12). Information for the reviewer:
the statement never drives the rules, and a difference is not a blocking flag."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def _money(v) -> Decimal | None:
    return None if v in (None, "") else Decimal(str(v)).quantize(CENT, ROUND_HALF_UP)


def statement_vs_record(statement: dict | None, snapshot: dict | None) -> list[dict]:
    if not statement or not snapshot:
        return []
    app = snapshot["application"]
    rows = []

    def add(field, label, stated, on_record, matches):
        rows.append({"field": field, "label": label, "stated": stated, "on_record": on_record, "matches": bool(matches)})

    rec_reason = app.get("hardship_reason_code")
    add("hardship_reason", "Hardship reason", statement["hardship_reason"], rec_reason, statement["hardship_reason"] == rec_reason)
    rec_start = app.get("hardship_start_date")
    add("hardship_start_date", "Hardship start date", statement["hardship_start_date"], rec_start,
        statement["hardship_start_date"] == rec_start)
    for key, rec_key, label in (("monthly_income", "stated_household_gross_monthly_income", "Monthly income"),
                                ("monthly_expenses", "monthly_living_expenses", "Monthly expenses")):
        s, r = _money(statement[key]), _money(app.get(rec_key))
        add(key, label, str(s), None if r is None else str(r), s is not None and s == r)
    rec_keep = app.get("borrower_intent") == "RETAIN"
    add("keep_home", "Intends to keep the home", "yes" if statement["keep_home"] else "no", "yes" if rec_keep else "no",
        statement["keep_home"] == rec_keep)
    return rows

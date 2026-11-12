"""Synthetic fact sets for rule-level tests. Not real cases."""
from __future__ import annotations

import json
import shutil
from datetime import date
from decimal import Decimal as D
from pathlib import Path

from loss_mit.rules.expr import MISSING, Context, Unknown, add_months, evaluate

ROOT = Path(__file__).resolve().parents[2]
RULES = ROOT / "rules"
EVAL = date(2026, 10, 15)


def months_ago(n: int, day_offset: int = 0) -> date:
    return add_months(EVAL, -n)


def base_facts(**over) -> dict:
    f = dict(
        investor="FNMA", evaluation_date=EVAL, loan_type="CONVENTIONAL", lien_position=D(1),
        occupancy_status="PRIMARY", property_type="SFR", current_upb=D("300000"), current_pi_payment=D("2000"),
        monthly_escrow_payment=D("500"), monthly_mi_premium=D(0), current_piti=D("2500"),
        current_interest_rate=D("0.05"), remaining_term_months=D(300), origination_date=months_ago(80),
        first_payment_date=months_ago(78), first_unpaid_installment_date=months_ago(3), days_past_due=D(75),
        months_past_due=D(3), total_arrearage=D("7500"), mod_capitalizable_amount=D("6000"),
        total_amount_to_reinstate=D("7700"), accrued_late_fees=D(200), prior_modification_count=D(0),
        prior_partial_claim_total=D(0), current_property_value=D("500000"), liquid_assets=D("1000"),
        monthly_living_expenses=D(3000), monthly_other_debt_payments=D(300), fema_disaster_declared=False,
        hardship_class="TEMPORARY", hardship_status="RESOLVED", evaluation_income=D("12000"),
        imminent_default_pass=False, documents_complete=True, prior_workout_count=D(0),
        prior_deferral_last_completion_date=None, prior_deferral_cumulative_months=D(0),
        prior_flex_mod_last_effective_date=None, prior_flex_redefault=False, prior_failed_trial_last_date=None,
        prior_permanent_option_last_date=None, forbearance_months=MISSING, forbearance_payment_reduction=MISSING,
        post_workout_escrow=MISSING, suspense_balance=D(0),
    )
    f.update(over)
    return f


def check_rule(rs, rule_id: str, facts: dict):
    """Evaluate one rule's `when` on a fact set. Returns True, False or 'unknown'."""
    rule = rs.rule(rule_id)
    r = evaluate(rule.when, Context(dict(facts), dict(rs.parameters), dict(rs.derived_facts)))
    return "unknown" if isinstance(r, Unknown) else bool(r)


def copy_rules(tmp: Path, edit=None) -> Path:
    dst = tmp / "rules"
    dst.mkdir()
    for p in RULES.glob("*.json"):
        shutil.copy(p, dst / p.name)
    if edit:
        edit(dst)
    return dst


def edit_json(path: Path, fn):
    raw = json.loads(path.read_text())
    fn(raw)
    path.write_text(json.dumps(raw, indent=2))

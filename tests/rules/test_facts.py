from datetime import date
from decimal import Decimal

from loss_mit.rules import PriorStepInputs, build_facts, scope_flags
from loss_mit.rules.expr import MISSING

from .support import eval_date_for, prior_for


def test_facts_for_a_real_case(snap, answers):
    s = snap("LM-2026-00001")
    prior = prior_for(answers, "LM-2026-00001", s)
    f = build_facts(s, prior)
    assert isinstance(f["current_piti"], Decimal) and f["current_piti"] == Decimal("2031.91")
    assert f["hardship_class"] == "TEMPORARY"
    assert f["evaluation_date"] == eval_date_for(s)
    assert f["prior_deferral_last_completion_date"] is None  # no event is None, not MISSING


def test_null_or_wrong_type_becomes_missing(snap):
    s = snap("LM-2026-00001")
    f = build_facts(s, PriorStepInputs(hardship_class="NOT_A_CLASS", hardship_status=None, evaluation_date=date(2026, 10, 1)))
    assert f["hardship_class"] is MISSING and f["hardship_status"] is MISSING
    assert f["evaluation_income"] is MISSING and f["documents_complete"] is MISSING


def test_no_money_fact_is_a_float(snap, answers):
    s = snap("LM-2026-00001")
    f = build_facts(s, prior_for(answers, "LM-2026-00001", s))
    assert not [k for k, v in f.items() if isinstance(v, float)]


def test_imminent_default_absent_is_not_passed_unless_imminent_class(snap):
    s = snap("LM-2026-00001")
    f = build_facts(s, PriorStepInputs(hardship_class="PERMANENT", hardship_status="ONGOING", evaluation_date=date(2026, 10, 1)))
    assert f["imminent_default_pass"] is False
    f = build_facts(s, PriorStepInputs(hardship_class="IMMINENT_DEFAULT", hardship_status="IMMINENT", evaluation_date=date(2026, 10, 1)))
    assert f["imminent_default_pass"] is MISSING


def test_scope_flags_pass_through(snap):
    s = snap("LM-2026-00001")
    assert scope_flags(s) == []

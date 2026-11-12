import dataclasses

import pytest

from loss_mit.rules import PlanChoices, compute_terms, load_rule_sets

from .factory import RULES
from .support import prior_for

IDX = load_rule_sets(RULES, use_cache=False)


def test_missing_fact_gives_cannot_decide_not_an_estimate(snap, answers):
    cid = "LM-2026-00002"
    s = snap(cid)
    s2 = s.model_copy(update={"loan": s.loan.model_copy(update={"current_piti": None})})
    t = compute_terms(s2, "REPAYMENT_PLAN", IDX, prior_for(answers, cid, s), investor="FNMA")
    assert t.status == "CANNOT_DECIDE" and "current_piti" in {m.fact for m in t.missing}
    assert t.figures == []


def test_forbearance_without_plan_choices_names_them(snap, answers):
    cid = "LM-2026-00042"
    s = snap(cid)
    p = prior_for(answers, cid, s, with_choices=False)
    t = compute_terms(s, "FORBEARANCE", IDX, p, investor="FHA")
    assert t.status == "CANNOT_DECIDE"
    assert {"forbearance_months", "forbearance_payment_reduction"} <= {m.fact for m in t.missing}


def test_forbearance_over_the_file_maximum_is_refused(snap, answers):
    cid = "LM-2026-00042"
    s = snap(cid)
    p = dataclasses.replace(prior_for(answers, cid, s, with_choices=False),
                            plan_choices=PlanChoices(forbearance_months=12, forbearance_payment_reduction=__import__("decimal").Decimal("0.5")))
    t = compute_terms(s, "FORBEARANCE", IDX, p, investor="FHA")
    assert t.status == "CANNOT_DECIDE" and any("outside" in m.reason for m in t.missing)


def test_disposition_and_unknown_options_are_not_computed(snap, answers):
    cid = "LM-2026-00002"
    s = snap(cid)
    p = prior_for(answers, cid, s)
    assert compute_terms(s, "SHORT_SALE", IDX, p, investor="FNMA").cannot_decide_reason == "OUT_OF_SCOPE"
    assert compute_terms(s, "NOT_AN_OPTION", IDX, p, investor="FNMA").cannot_decide_reason == "UNKNOWN_OPTION"


def test_unknown_investor_terms(snap, answers):
    cid = "LM-2026-00002"
    s = snap(cid)
    t = compute_terms(s, "REPAYMENT_PLAN", IDX, prior_for(answers, cid, s), investor="NOPE")
    assert t.status == "CANNOT_DECIDE" and t.cannot_decide_reason == "UNKNOWN_INVESTOR"

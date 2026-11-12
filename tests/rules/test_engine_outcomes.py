import dataclasses
from decimal import Decimal

import pytest

from loss_mit.rules import DocumentFindings, EligibilityStatus, evaluate_eligibility, load_rule_sets
from loss_mit.rules.results import EligibilityResult

from .factory import RULES
from .support import prior_for

IDX = load_rule_sets(RULES, use_cache=False)


def run(snap, answers, cid, investor="FNMA", snapshot=None, prior_edit=None):
    s = snapshot or snap(cid)
    p = prior_for(answers, cid, snap(cid))
    if prior_edit:
        p = dataclasses.replace(p, **prior_edit)
    return evaluate_eligibility(s, investor, p, IDX), s


def with_loan(s, **upd):
    return s.model_copy(update={"loan": s.loan.model_copy(update=upd)})


def test_hierarchy_order_decides_the_recommendation(snap, answers):
    # LM-2026-00024: reinstatement and repayment plan are both eligible. Reinstatement ranks first.
    res, _ = run(snap, answers, "LM-2026-00024")
    elig = {o.option: o.eligible for o in res.options}
    assert elig["REINSTATEMENT"] is True and elig["REPAYMENT_PLAN"] is True
    assert res.recommended_option == "REINSTATEMENT"
    assert res.status == EligibilityStatus.RECOMMENDED and res.requires_review


def test_no_retention_option_lists_failed_rules_and_needs_second_reviewer(snap, answers):
    res, _ = run(snap, answers, "LM-2026-00158")  # prior failed flex mod within 12 months
    assert res.status == EligibilityStatus.NO_RETENTION_OPTION
    assert res.requires_second_reviewer and res.disposition_referral
    failed = {o.rule_id for e in res.options for o in e.outcomes if o.passed is False}
    assert "FNMA-FLEX-004" in failed
    dispo = [e for e in res.options if not e.in_scope]
    assert dispo and all(not e.evaluated and "out of scope" in e.note for e in dispo)


def test_every_outcome_cites_rule_id_and_version(snap, answers):
    res, _ = run(snap, answers, "LM-2026-00002")
    assert res.rule_set.version == "2026.01" and res.rule_set.investor == "FNMA"
    for e in res.options:
        for o in e.outcomes:
            assert o.rule_id.startswith("FNMA-") and o.rule_set.version == "2026.01"
            assert isinstance(o.inputs_used, dict)
    assert res.unverified is True


def test_bankruptcy_is_out_of_scope(snap, answers):
    s = snap("LM-2026-00002")
    res, _ = run(snap, answers, "LM-2026-00002", snapshot=with_loan(s, bankruptcy_status="CHAPTER_13"))
    assert res.status == EligibilityStatus.CANNOT_DECIDE and res.cannot_decide_reason == "OUT_OF_SCOPE"
    assert res.recommended_option is None and "BANKRUPTCY_ACTIVE" in res.scope_flags


def test_scra_and_foreclosure_only_add_flags(snap, answers):
    base, s = run(snap, answers, "LM-2026-00002")
    res, _ = run(snap, answers, "LM-2026-00002", snapshot=with_loan(s, scra_active_duty=True, foreclosure_status="SALE_SCHEDULED"))
    assert res.status == base.status and res.recommended_option == base.recommended_option
    assert {"SCRA_ACTIVE_DUTY", "FORECLOSURE_SALE_SCHEDULED"} <= set(res.scope_flags)


def test_unknown_investor_never_falls_back(snap, answers):
    res, _ = run(snap, answers, "LM-2026-00002", investor="NOPE")
    assert res.status == EligibilityStatus.CANNOT_DECIDE and res.cannot_decide_reason == "UNKNOWN_INVESTOR"
    assert res.recommended_option is None


def test_incomplete_documents_cannot_decide_and_name_the_items(snap, answers):
    res, _ = run(snap, answers, "LM-2026-00002", prior_edit={
        "document_findings": DocumentFindings(False, ("PAYSTUB_1",), ("BANK_STATEMENT_M2",), ())})
    assert res.status == EligibilityStatus.CANNOT_DECIDE and res.cannot_decide_reason == "DOCUMENTS_INCOMPLETE"
    assert {m.fact for m in res.missing} == {"document:PAYSTUB_1", "document:BANK_STATEMENT_M2"}


def test_no_rule_set_in_effect_cannot_decide(snap, answers):
    from datetime import date
    res, _ = run(snap, answers, "LM-2026-00002", prior_edit={"evaluation_date": date(2020, 1, 1)})
    assert res.status == EligibilityStatus.CANNOT_DECIDE and res.cannot_decide_reason == "NO_RULE_SET_IN_EFFECT"


def test_missing_evaluation_date_cannot_decide(snap, answers):
    res, _ = run(snap, answers, "LM-2026-00002", prior_edit={"evaluation_date": None})
    assert res.status == EligibilityStatus.CANNOT_DECIDE and [m.fact for m in res.missing] == ["evaluation_date"]


def test_imminent_default_class_without_indicator_cannot_decide(snap, answers):
    res, _ = run(snap, answers, "LM-2026-00181", prior_edit={"imminent_default_pass": None})
    assert res.status == EligibilityStatus.CANNOT_DECIDE
    assert "imminent_default_pass" in {m.fact for m in res.missing}


def test_result_is_json_serialisable(snap, answers):
    res, _ = run(snap, answers, "LM-2026-00002")
    assert EligibilityResult.model_validate_json(res.model_dump_json()).recommended_option == res.recommended_option

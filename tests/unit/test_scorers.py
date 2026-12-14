"""Spec 007 FR-009/FR-010, SC-005: scores are exact comparisons with the answer key, computed by code.

Answer rows are the real DEVELOPMENT rows of the sample cases, read through the evaluation package; the records are
small hand-made dicts in the shape `CaseWorkflowService.get()` returns."""
import pytest

from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository
from loss_mit.evaluation.scorers import load_config, score_case

CFG = load_config()
FLAGS = CFG["flag_map"]


@pytest.fixture(scope="module")
def answers(built, tmp_path_factory):
    out, _ = built
    repo = AnswerKeyRepository(out / "answer_key.db", access_log=tmp_path_factory.mktemp("k") / "log.db")
    rows = {cid: repo.development_answers(cid)[0] for cid in CFG["sample_cases"]}
    repo.close()
    return rows


def by_name(scores):
    return {s.name: s for s in scores}


def record_for(a, *, outcome="RECOMMENDED", option=None, terms=None, findings=(), scope=(), second=False, deadlines=(),
               runs=None):
    option = a["expected_option"] if option is None else option
    terms = terms if terms is not None else (
        [{"name": "post_mod_pi", "value": a["expected_post_workout_pi"]}] if a["expected_post_workout_pi"] else
        [{"name": "post_workout_payment", "value": a["expected_post_workout_piti"]}] if a["expected_post_workout_piti"] else [])
    return {"status": "AWAITING_REVIEW", "findings": [{"kind": k} for k in findings], "deadlines": list(deadlines),
            "draft": {"outcome": outcome, "recommended_option": option, "terms": terms, "requires_second_review": second,
                      "detail": {"scope_flags": list(scope)}},
            "agent_runs": runs if runs is not None else [
                {"agent": n, "outcome": "COMPLETED", "steps": [{}] * 6, "seconds": 12.5} for n in ("DOCUMENT", "HARDSHIP_INCOME", "OPTIONS")]}


def test_the_sample_is_six_development_cases(answers):
    assert len(CFG["sample_cases"]) == 6 and all(a["dataset_split"] == "DEVELOPMENT" for a in answers.values())


def test_a_matching_record_scores_all_true(answers):
    a = answers["LM-2026-00001"]                    # FHA approve, partial claim, PITI, no flags
    s = by_name(score_case(record_for(a), a, FLAGS))
    assert s["outcome_match"].value and s["option_match"].value and s["figures_match"].value and s["findings_match"].value
    assert s["findings_unmapped"].value == 0
    assert s["agent.DOCUMENT.result"].value == "COMPLETED" and s["agent.OPTIONS.steps"].value == 6
    assert s["agent.HARDSHIP_INCOME.seconds"].value == 12.5


def test_a_wrong_option_and_a_figure_outside_the_tolerance_are_named(answers):
    a = answers["LM-2026-00001"]
    piti = float(a["expected_post_workout_piti"]) + float(a["terms_tolerance_usd"]) + 0.5
    s = by_name(score_case(record_for(a, option="REPAYMENT_PLAN", terms=[{"name": "post_workout_payment", "value": piti}]), a, FLAGS))
    assert s["option_match"].value is False and "REPAYMENT_PLAN" in s["option_match"].comment
    assert s["figures_match"].value is False and "post-workout payment" in s["figures_match"].comment


def test_a_stopped_agent_with_no_draft_scores_false_and_reports_the_stop(answers):
    a = answers["LM-2026-00142"]
    rec = {"status": "AGENT_STOPPED", "draft": None, "findings": [], "deadlines": [],
           "agent_runs": [{"agent": "DOCUMENT", "outcome": "STOPPED_UNSUPPORTED", "steps": [{}] * 3, "seconds": 4.0}]}
    s = by_name(score_case(rec, a, FLAGS))
    assert s["outcome_match"].value is False and s["figures_match"].value is False
    assert s["agent.DOCUMENT.result"].value == "STOPPED_UNSUPPORTED"
    assert "agent.OPTIONS.result" not in s                  # an agent that did not run gets no score


def test_flags_are_compared_through_the_map_both_ways(answers):
    a = answers["LM-2026-00142"]                    # expects CONTRADICTORY_DOCUMENTS
    assert by_name(score_case(record_for(a, findings=["CONFLICT"]), a, FLAGS))["findings_match"].value is True
    s = by_name(score_case(record_for(a), a, FLAGS))
    assert s["findings_match"].value is False and "CONTRADICTORY_DOCUMENTS missing" in s["findings_match"].comment
    b = answers["LM-2026-00001"]                    # expects no flags: an extra one is a mismatch too
    s = by_name(score_case(record_for(b, scope=["SCRA_ACTIVE_DUTY"]), b, FLAGS))
    assert s["findings_match"].value is False and "SCRA_PROTECTED unexpected" in s["findings_match"].comment


def test_denial_flags_and_an_unmapped_flag(answers):
    a = answers["LM-2026-00067"]                    # deny; DENIAL_REQUIRES_SECOND_REVIEWER | DISPOSITION_REFERRAL
    rec = record_for(a, outcome="NO_RETENTION_OPTION", option="", second=True, scope=["DISPOSITION_REQUESTED"])
    s = by_name(score_case(rec, a, FLAGS))
    assert s["outcome_match"].value and s["findings_match"].value and "option_match" not in s
    unmapped = {"expected_flags": "PRIOR_WORKOUT_ON_FILE", **{k: v for k, v in a.items() if k != "expected_flags"}}
    s = by_name(score_case(record_for(a, outcome="NO_RETENTION_OPTION", option="", second=False), unmapped, FLAGS))
    assert s["findings_unmapped"].value == 1 and "PRIOR_WORKOUT_ON_FILE" in s["findings_unmapped"].comment


def test_disposition_scenarios_expect_out_of_scope():
    a = {"case_id": "X", "scenario_code": "S10", "expected_decision": "APPROVE_RECOMMENDED",
         "expected_option": "FHA_PRE_FORECLOSURE_SALE", "expected_flags": None}
    rec = {"status": "AWAITING_REVIEW", "findings": [], "deadlines": [], "agent_runs": [],
           "draft": {"outcome": "OUT_OF_SCOPE", "recommended_option": None, "terms": [], "detail": {}}}
    s = by_name(score_case(rec, a, FLAGS))
    assert s["outcome_match"].value is True and "option_match" not in s and "figures_match" not in s


def test_no_record_is_a_case_error():
    assert [x.name for x in score_case(None, {}, FLAGS)] == ["case_error"]

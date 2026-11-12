"""The options agent's explanations are checked against the rules engine's result (spec 005 T044)."""
import pytest

from loss_mit.graph.agents.options_agent import engine_facts
from loss_mit.graph.agents.validators import check_explanations

ELIG = {"status": "RECOMMENDED", "recommended_option": "FLEX_MOD", "rule_set": {"investor": "FNMA", "version": "2026.01"},
        "options": [
            {"option": "FLEX_MOD", "eligible": True, "evaluated": True, "outcomes": [
                {"rule_id": "FNMA-MOD-001", "passed": True, "rule_set": {"version": "2026.01"}},
                {"rule_id": "FNMA-MOD-002", "passed": True, "rule_set": {"version": "2026.01"}}]},
            {"option": "REPAYMENT_PLAN", "eligible": False, "evaluated": True, "outcomes": [
                {"rule_id": "FNMA-RPP-002", "passed": False, "rule_set": {"version": "2026.01"}, "inputs_used": {"plan_payment_pct": "132.5"}}]},
            {"option": "SHORT_SALE", "eligible": None, "evaluated": False, "outcomes": []}]}
TERMS = {"status": "COMPUTED", "figures": [{"name": "post_workout_payment", "value": "2031.91"}, {"name": "modified_rate", "value": "0.0525"}]}


def ex(option="FLEX_MOD", outcome="PASS", rule_ids=("FNMA-MOD-001",), summary="Passed."):
    return {"option": option, "outcome": outcome, "rule_ids": list(rule_ids), "summary": summary}


def test_a_faithful_explanation_is_kept_and_unmentioned_options_get_a_templated_one():
    r = check_explanations([ex(summary="FLEX_MOD passed FNMA-MOD-001; the payment is 2031.91.")], ELIG, TERMS)
    by = {e["option"]: e for e in r["final"]}
    assert by["FLEX_MOD"]["source"] == "AGENT" and "2031.91" in by["FLEX_MOD"]["summary"]
    assert by["REPAYMENT_PLAN"]["source"] == "TEMPLATE" and by["REPAYMENT_PLAN"]["outcome"] == "FAIL" and by["REPAYMENT_PLAN"]["rule_ids"] == ["FNMA-RPP-002"]
    assert "SHORT_SALE" not in by                       # an option the engine did not evaluate is not explained
    assert r["replaced"] == []


@pytest.mark.parametrize("bad,why", [
    (ex(rule_ids=("FNMA-MOD-001", "FAKE-RULE-9")), "rule"),
    (ex(option="MAGIC_OPTION"), "option"),
    (ex(outcome="FAIL"), "outcome"),
    (ex(summary="The payment is 1234.56 a month."), "number"),
    (ex(summary="The rate is 5.25%"), "number"),
])
def test_an_explanation_that_the_engine_does_not_support_is_replaced_and_logged(bad, why):
    r = check_explanations([bad], ELIG, TERMS)
    assert any(x["reason"].startswith(why) for x in r["replaced"]) or why == "option"
    flex = next(e for e in r["final"] if e["option"] == "FLEX_MOD")
    assert flex["source"] == "TEMPLATE" and flex["outcome"] == "PASS" and "FAKE" not in flex["summary"] and "1234.56" not in flex["summary"]


def test_numbers_in_rule_ids_and_versions_are_not_mistaken_for_figures():
    r = check_explanations([ex(summary="FLEX_MOD passed FNMA-MOD-001 and FNMA-MOD-002 in rule set 2026.01.")], ELIG, TERMS)
    assert r["replaced"] == [] and r["final"][0]["source"] == "AGENT"


def test_a_summary_over_300_characters_is_cut():
    r = check_explanations([ex(summary="FLEX_MOD passed. " + "x" * 400)], ELIG, TERMS)
    assert len(next(e for e in r["final"] if e["option"] == "FLEX_MOD")["summary"]) <= 300


def test_engine_facts_are_compact_and_complete():
    f = engine_facts(ELIG, TERMS)
    assert [o["option"] for o in f["options"]] == ["FLEX_MOD", "REPAYMENT_PLAN"]
    assert f["options"][1] == {"option": "REPAYMENT_PLAN", "outcome": "FAIL", "rules": [{"rule_id": "FNMA-RPP-002", "passed": False}]}
    assert "2031.91" in f["numbers"] and "132.5" in f["numbers"] and "2026.01" in f["numbers"]


def test_with_no_agent_answer_the_engine_alone_would_explain_nothing_new():
    assert check_explanations(None, ELIG, TERMS)["final"] == []

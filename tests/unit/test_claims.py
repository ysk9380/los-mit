"""Claim checks (spec 006 T009): an answer is accepted only if the agent's own tool results support it."""
import pytest

from loss_mit.graph.agents.answers import DocumentAnswer, HardshipAnswer, OptionsAnswer
from loss_mit.graph.agents.claims import check_document_answer, check_hardship_answer, check_options_answer
from loss_mit.graph.agents.loop import UnsupportedClaim


def L(tool, result, **args):
    return {"n": 1, "tool": tool, "args": args, "result": result}


def doc_ledger(missing=(), stale=(), conflicts=(), flagged=()):
    return [L("check_completeness", {"required": ["A", "B"], "present": ["A"], "missing": list(missing)}),
            L("check_staleness", {"limit_days": 90, "items": [{"document_type": d} for d in stale]}),
            L("check_legibility", {"items": []}),
            L("find_conflicts", {"items": [{"fact": f, "documents": ["A", "B"]} for f in conflicts], "_evidence": []}),
            L("scan_instructions", {"items": [{"document_type": d, "page": "p1", "text_withheld": True} for d in flagged], "_evidence": []})]


def doc_answer(**kw):
    return DocumentAnswer(**{"missing": [], "stale": [], "illegible": [], "conflicts": [], "instruction_text_documents": [], **kw})


def test_a_document_answer_equal_to_the_tool_results_is_accepted():
    accepted = check_document_answer(doc_answer(missing=["B"]), doc_ledger(missing=["B"]))
    assert accepted == [{"category": "missing", "item": "B"}]


def test_a_document_answer_with_a_claim_no_tool_returned_is_rejected():
    with pytest.raises(UnsupportedClaim, match="stale: A is not in the tool result"):
        check_document_answer(doc_answer(stale=["A"]), doc_ledger())


def test_a_document_answer_that_leaves_out_what_a_tool_found_is_rejected():
    with pytest.raises(UnsupportedClaim, match="has B but the answer does not"):
        check_document_answer(doc_answer(), doc_ledger(missing=["B"]))


def test_nothing_found_needs_the_tool_to_have_been_called():
    with pytest.raises(UnsupportedClaim, match="check_staleness was not called"):
        check_document_answer(doc_answer(), [e for e in doc_ledger() if e["tool"] != "check_staleness"])


def hard_answer(**kw):
    return HardshipAnswer(**{"hardship_class": "TEMPORARY", "hardship_status": "RESOLVED", "evaluation_income_source": "STATED_CONFIRMED_BY_DOCUMENTS",
                             "observations": [], **kw})


def hard_ledger(cls="TEMPORARY", status="RESOLVED", basis="STATED_CONFIRMED_BY_DOCUMENTS", letter=False):
    out = [L("map_hardship_code", {"hardship_class": cls, "hardship_status": status, "basis": "CODED"}),
           L("reconcile_income", {"evaluation_income": "5000.00", "income_basis": basis, "lines": []})]
    return out + ([L("read_hardship_letter", {"untrusted": True})] if letter else [])


def test_a_hardship_answer_equal_to_the_tools_is_accepted_and_unknown_observation_codes_are_dropped():
    out = check_hardship_answer(hard_answer(observations=["LETTER_AMBIGUOUS", "MADE_UP"]), hard_ledger(), {"LETTER_AMBIGUOUS": "x"})
    assert out == {"basis": "CODED", "observations": ["LETTER_AMBIGUOUS"], "dropped": ["MADE_UP"]}


def test_a_hardship_class_that_differs_from_the_tool_is_rejected():
    with pytest.raises(UnsupportedClaim, match="hardship_class"):
        check_hardship_answer(hard_answer(hardship_class="PERMANENT"), hard_ledger(), {})


def test_a_class_from_letter_text_needs_the_letter_to_have_been_read():
    ledger = hard_ledger(cls=None, status=None)
    with pytest.raises(UnsupportedClaim, match="read_hardship_letter"):
        check_hardship_answer(hard_answer(hardship_status="UNKNOWN"), ledger, {})
    ok = check_hardship_answer(hard_answer(hardship_status="UNKNOWN"), hard_ledger(cls=None, status=None, letter=True), {})
    assert ok["basis"] == "MODEL"


def test_an_income_source_that_differs_from_the_calculation_is_rejected():
    with pytest.raises(UnsupportedClaim, match="evaluation_income_source"):
        check_hardship_answer(hard_answer(evaluation_income_source="UNRESOLVED"), hard_ledger(), {})


ELIG = {"status": "RECOMMENDED", "recommended_option": "FHA_PC",
        "options": [{"option": "FHA_PC", "outcome": "PASS", "rules": [{"rule_id": "FHA-ELIG-001", "passed": True}]}], "_full": {}}


def opt_ledger(with_terms=True):
    out = [L("evaluate_eligibility", ELIG)]
    return out + ([L("compute_terms", {"option": "FHA_PC", "figures": [{"name": "partial_claim", "value": "11716.16"}], "_full": {}}, option="FHA_PC")] if with_terms else [])


def test_an_explanation_matching_the_engine_is_accepted():
    ans = OptionsAnswer(explanations=[{"option": "FHA_PC", "outcome": "PASS", "rule_ids": ["FHA-ELIG-001"], "summary": "FHA_PC passes under FHA-ELIG-001 with 11716.16."}])
    assert check_options_answer(ans, opt_ledger())[0]["source"] == "AGENT"


@pytest.mark.parametrize("bad,match", [({"rule_ids": ["FAKE-1"]}, "rule: FAKE-1"), ({"outcome": "FAIL"}, "outcome"),
                                        ({"summary": "The payment is 1234.56."}, "number: 1234.56"), ({"option": "NOPE"}, "option: NOPE")])
def test_an_explanation_the_engine_does_not_support_is_rejected(bad, match):
    e = {"option": "FHA_PC", "outcome": "PASS", "rule_ids": ["FHA-ELIG-001"], "summary": "ok", **bad}
    with pytest.raises(UnsupportedClaim, match=match):
        check_options_answer(OptionsAnswer(explanations=[e]), opt_ledger())


def test_terms_must_have_been_computed_for_the_recommended_option():
    with pytest.raises(UnsupportedClaim, match="compute_terms was not called"):
        check_options_answer(OptionsAnswer(explanations=[]), opt_ledger(with_terms=False))

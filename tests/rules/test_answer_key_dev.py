"""Fannie Mae core development cases against the answer key (through the evaluation package only)."""
from .support import render, score_investor


def test_fnma_development_cases_match_the_answer_key(snap, answers, idx, capsys):
    s, fails = score_investor(answers, snap, idx, "FNMA")
    with capsys.disabled():
        print("\n" + render("FNMA", s, fails))
    assert s["n"] == 63
    assert s["decision"] == s["n"], fails
    assert s["option"] == s["n"], fails
    assert s["pay_ok"] == s["pay_n"], fails
    assert s["fig_ok"] == s["fig_n"], fails
    assert s["rule_ids"] == s["n"], fails
    assert s["incomplete_ok"] == s["incomplete_n"], fails

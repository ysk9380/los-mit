"""Freddie Mac core development cases: a generalisation check. REPORT ONLY.

This test never fails on accuracy and MUST NOT be used to change any rule value or code. Its numbers are recorded in
specs/002-rules-engine-calculator/test-run.md. Held-out cases are never read.
"""
from .support import render, score_investor


def test_fhlmc_generalisation_report_only(snap, answers, idx, capsys):
    s, fails = score_investor(answers, snap, idx, "FHLMC")
    with capsys.disabled():
        print("\n" + render("FHLMC (report only, not tuned)", s, fails))
    assert s["n"] == 28  # structure only

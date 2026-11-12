import csv
from pathlib import Path

import pytest

from loss_mit.data.reads import CaseNotFound, find_case_by_loan_number

SRC = Path(__file__).resolve().parents[2] / "data" / "source"


def loans_by_split():
    gt = {r["case_id"]: r["dataset_split"] for r in csv.DictReader(open(SRC / "ground_truth.csv"))}
    out = {"DEVELOPMENT": None, "HOLDOUT": None}
    for r in csv.DictReader(open(SRC / "loans.csv")):
        sp = gt[r["case_id"]]
        out[sp] = out[sp] or (r["loan_number"], r["case_id"])
    return out


def test_development_loan_finds_its_case(built_env):
    loan, case = loans_by_split()["DEVELOPMENT"]
    assert find_case_by_loan_number(loan) == case
    assert find_case_by_loan_number("3153581317") == "LM-2026-00001"


def test_unknown_and_heldout_raise_the_same_error(built_env):
    held, _ = loans_by_split()["HOLDOUT"]
    messages = []
    for loan in (held, "9999999999"):
        with pytest.raises(CaseNotFound) as e:
            find_case_by_loan_number(loan)
        messages.append(str(e.value).replace(loan, "X"))
    assert messages[0] == messages[1]


@pytest.mark.parametrize("bad", ["", "abc", "123 456", "12-34", "1e5", "' or 1=1 --"])
def test_non_digits_are_rejected_before_any_query(built_env, bad):
    with pytest.raises(ValueError):
        find_case_by_loan_number(bad)

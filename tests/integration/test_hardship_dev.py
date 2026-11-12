"""Hardship, income and end-to-end outcome versus the answer key, DEVELOPMENT cases only, through the evaluation
package only (T057). The rules were set on these same cases, so these are consistency figures, not independent ones.
Cases with S10 or S11 (disposition scenarios) are scored separately because disposition is out of scope."""
import collections
import csv
from decimal import Decimal
from pathlib import Path

import pytest

from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository

SRC = Path(__file__).resolve().parents[2] / "data" / "source"
DECISION = {"RECOMMENDED": "APPROVE_RECOMMENDED", "NO_RETENTION_OPTION": "DENY", "CANNOT_DECIDE": "INCOMPLETE_NOTICE",
            "OUT_OF_SCOPE": "OUT_OF_SCOPE"}


@pytest.fixture()
def key(built, tmp_path):
    out, _ = built
    r = AnswerKeyRepository(out / "answer_key.db", access_log=tmp_path / "log.db")
    yield r
    r.close()


def test_hardship_income_and_outcome_versus_the_key(wf, key, built_env, capsys):
    answers = {g["case_id"]: g for g in key.development_answers()}
    c = collections.Counter()
    misses = collections.defaultdict(list)
    for cid, g in sorted(answers.items()):
        wf.submit(cid)
        if wf.get(cid)["status"] == "AWAITING_DOCUMENTS":
            wf.resume(cid, "intake-clerk-1", True)
        got = wf.get(cid)
        a, d = got["assessment"], got["draft"]
        scope = "disposition" if g["scenario_code"] in ("S10", "S11") else "core"
        c[(scope, "n")] += 1
        exp_cls = "IMMINENT_DEFAULT" if g["expected_hardship_status"] == "IMMINENT" else g["expected_hardship_type"]
        if a["hardship_class"] is not None:
            c[(scope, "class_given")] += 1
            ok = a["hardship_class"] == exp_cls
            c[(scope, "class_ok")] += ok
            if not ok:
                misses["class"].append((cid, exp_cls, a["hardship_class"]))
            if a["hardship_status"] is not None:
                c[(scope, "status_given")] += 1
                c[(scope, "status_ok")] += a["hardship_status"] == g["expected_hardship_status"]
        prior = key.development_prior_step_inputs(cid)
        exp_income = Decimal(str(prior["evaluation_income"])) if prior["evaluation_income"] not in (None, "") else None
        if a["evaluation_income"] is not None and exp_income is not None:
            c[(scope, "income_given")] += 1
            ok = abs(Decimal(a["evaluation_income"]) - exp_income) <= Decimal("0.01")
            c[(scope, "income_ok")] += ok
            if not ok:
                misses["income"].append((cid, str(exp_income), a["evaluation_income"]))
        if scope == "disposition":      # out of scope: the only correct behaviour is to decline to recommend
            c[(scope, "out_of_scope_ok")] += d["outcome"] == "OUT_OF_SCOPE" and not d["recommended_option"]
            continue
        c[(scope, "decision_ok")] += DECISION[d["outcome"]] == g["expected_decision"]
        if DECISION[d["outcome"]] != g["expected_decision"]:
            misses["decision"].append((cid, g["scenario_code"], g["expected_decision"], d["outcome"],
                                       d["detail"].get("cannot_decide_reason")))
        if g["expected_option"] and d["outcome"] == "RECOMMENDED":
            c[(scope, "option_n")] += 1
            c[(scope, "option_ok")] += d["recommended_option"] == g["expected_option"]
            if d["recommended_option"] != g["expected_option"]:
                misses["option"].append((cid, g["expected_option"], d["recommended_option"]))
    with capsys.disabled():
        print("\nHARDSHIP / INCOME / OUTCOME vs KEY (development cases)")
        for scope in ("core", "disposition"):
            print(f"  [{scope}] cases {c[(scope, 'n')]}: decision agrees {c[(scope, 'decision_ok')]}; "
                  f"declined as out of scope {c[(scope, 'out_of_scope_ok')]}; "
                  f"class {c[(scope, 'class_ok')]}/{c[(scope, 'class_given')]} given; "
                  f"status {c[(scope, 'status_ok')]}/{c[(scope, 'status_given')]} given; "
                  f"income {c[(scope, 'income_ok')]}/{c[(scope, 'income_given')]} given; "
                  f"option {c[(scope, 'option_ok')]}/{c[(scope, 'option_n')]} where recommended")
        for k, v in misses.items():
            print(f"  misses ({k}): {len(v)}", v[:12])
    # nothing below is tuned to the key beyond what is recorded in docs/decisions-workflow.md; floors only guard regressions
    assert c[("disposition", "out_of_scope_ok")] == c[("disposition", "n")] == 20
    assert c[("core", "class_ok")] == c[("core", "class_given")]
    assert c[("core", "income_ok")] == c[("core", "income_given")]

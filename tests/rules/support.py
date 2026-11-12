"""Helpers for answer-key comparison tests. Development cases only; reads the answer key through the evaluation
package only."""
from __future__ import annotations

import os
import re
from datetime import date
from decimal import Decimal

from loss_mit.evaluation.answer_key_repository import AnswerKeyRepository
from loss_mit.rules import PlanChoices, PriorStepInputs

EVAL_DATE = date(2026, 10, 15)  # package as-of date (README)
STATUS_TO_DECISION = {"RECOMMENDED": "APPROVE_RECOMMENDED", "NO_RETENTION_OPTION": "DENY",
                      "CANNOT_DECIDE": "INCOMPLETE_NOTICE"}


def expand_ids(s: str | None) -> set[str]:
    """'FNMA-FLEX-001..007|FNMA-HARD-001' -> set of ids."""
    out: set[str] = set()
    for part in (s or "").split("|"):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^(.*?)(\d+)\.\.(\d+)$", part)
        if m:
            pre, a, b = m.group(1), m.group(2), m.group(3)
            for n in range(int(a), int(b) + 1):
                out.add(f"{pre}{n:0{len(a)}d}")
        else:
            out.add(part)
    return out


def repo(built_dir, log):
    return AnswerKeyRepository(built_dir / "answer_key.db", access_log=log)


def core_dev(repo_, investor=None):
    return [g for g in repo_.development_answers()
            if g["scenario_code"] not in ("S10", "S11") and (investor is None or g["investor"] == investor)]


def eval_date_for(snapshot) -> date:
    """Test input: each case is evaluated as of its own application received date."""
    return snapshot.application.application_received_date or EVAL_DATE


def prior_for(repo_, case_id, snapshot=None, with_choices=True) -> PriorStepInputs:
    d = repo_.development_prior_step_inputs(case_id)
    when = eval_date_for(snapshot) if snapshot is not None else EVAL_DATE
    choices = PlanChoices()
    if with_choices:
        for w in repo_.development_workout_terms(case_id):
            if "FORBEARANCE" in w["option_code"] and w["forbearance_months"]:
                choices = PlanChoices(forbearance_months=int(float(w["forbearance_months"])),
                                      forbearance_payment_reduction=-Decimal(str(w["payment_change_pct"])))
    return PriorStepInputs.from_dict(d, when, choices)


# ---- scoring helper used by the answer-key comparison tests --------------------------------------------------------
def score_investor(repo_, snap_fn, idx, investor):
    """Run every core development case for one investor and compare with the answer key.

    Returns (summary dict, failures list). Development cases only, through the evaluation package only.
    """
    from loss_mit.rules import compute_terms, evaluate_eligibility

    keys = ("n", "decision", "option", "rule_ids", "pay_n", "pay_ok", "fig_n", "fig_ok", "incomplete_n", "incomplete_ok")
    s = {k: 0 for k in keys}
    fails: list[str] = []
    for g in core_dev(repo_, investor):
        cid = g["case_id"]
        snapshot = snap_fn(cid)
        p = prior_for(repo_, cid, snapshot)
        res = evaluate_eligibility(snapshot, investor, p, idx)
        s["n"] += 1
        dec = STATUS_TO_DECISION[res.status.value]
        if dec == g["expected_decision"]:
            s["decision"] += 1
        else:
            fails.append(f"{cid} decision expected {g['expected_decision']} got {dec} ({res.cannot_decide_reason})")
        if (res.recommended_option or "") == (g["expected_option"] or ""):
            s["option"] += 1
        else:
            fails.append(f"{cid} option expected {g['expected_option']} got {res.recommended_option}")
        cited = {o.rule_id for e in res.options for o in e.outcomes}
        missing_ids = expand_ids(g["expected_rule_ids"]) - cited
        if not missing_ids:
            s["rule_ids"] += 1
        else:
            fails.append(f"{cid} expected rule ids not cited: {sorted(missing_ids)}")
        if g["expected_decision"] == "INCOMPLETE_NOTICE":
            s["incomplete_n"] += 1
            s["incomplete_ok"] += int(res.status.value == "CANNOT_DECIDE" and res.cannot_decide_reason == "DOCUMENTS_INCOMPLETE")
        if not g["expected_option"]:
            continue
        t = compute_terms(snapshot, g["expected_option"], idx, p, investor=investor)
        if t.status != "COMPUTED":
            fails.append(f"{cid} terms CANNOT_DECIDE {t.cannot_decide_reason} {[m.fact for m in t.missing]}")
            continue
        tol = Decimal(str(g["terms_tolerance_usd"] or "1"))
        vals = {f.name: f.value for f in t.figures}
        if g["expected_post_workout_pi"]:
            exp, got, label = Decimal(g["expected_post_workout_pi"]), vals.get("post_mod_pi"), "post_mod_pi"
        elif g["expected_post_workout_piti"]:
            exp = Decimal(g["expected_post_workout_piti"])
            got = next((vals[k] for k in ("post_workout_payment", "plan_total_payment", "forbearance_payment")
                        if k in vals), None)
            label = "payment"
        else:
            exp = got = None
            label = ""
        if exp is not None:
            s["pay_n"] += 1
            if got is not None and abs(Decimal(str(got)) - exp) <= tol:
                s["pay_ok"] += 1
            else:
                fails.append(f"{cid} {label} expected {exp} got {got}")
        # other figures where the key states them
        w = repo_.development_workout_terms(cid)
        w = w[0] if w else {}
        for key_col, fig, kind in (("capitalized_arrearage", "capitalized_amount", "money"),
                                   ("modified_interest_rate", "modified_rate", "rate"),
                                   ("modified_term_months", "modified_term_months", "int"),
                                   ("partial_claim_amount", "partial_claim_amount", "money"),
                                   ("deferred_balance", "deferred_balance", "money"),
                                   ("principal_forbearance_amount", "principal_forbearance", "money"),
                                   ("repayment_plan_months", "plan_months", "int")):
            if w.get(key_col) in (None, "") or fig not in vals:
                continue
            s["fig_n"] += 1
            e, gv = Decimal(str(w[key_col])), Decimal(str(vals[fig]))
            limit = {"money": tol, "rate": Decimal("0.000001"), "int": Decimal("0")}[kind]
            if abs(e - gv) <= limit:
                s["fig_ok"] += 1
            else:
                fails.append(f"{cid} {fig} expected {e} got {gv}")
    return s, fails


def render(investor, s, fails) -> str:
    lines = [f"{investor}: cases {s['n']} | decision {s['decision']}/{s['n']} | option {s['option']}/{s['n']} | "
             f"rule ids cited {s['rule_ids']}/{s['n']} | payment within tolerance {s['pay_ok']}/{s['pay_n']} | "
             f"other figures {s['fig_ok']}/{s['fig_n']} | incomplete notice cases {s['incomplete_ok']}/{s['incomplete_n']}"]
    lines += [f"  FAIL {f}" for f in fails]
    return "\n".join(lines)

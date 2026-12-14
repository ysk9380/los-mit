"""Deterministic scores for one case run against its answer-key row (spec 007 FR-009, FR-010; research R9).

Pure functions: a stored case record (`CaseWorkflowService.get`) plus one DEVELOPMENT `ground_truth` row plus the flag
map in `config/evaluation.yaml` give a list of scores. No model scores anything. Only the evaluation script and tests
import this module (it lives in `loss_mit.evaluation`, which the runtime never imports).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config" / "evaluation.yaml"

# the system's outcome -> the answer key's decision (same map as tests/integration/test_hardship_dev.py)
DECISION = {"RECOMMENDED": "APPROVE_RECOMMENDED", "NO_RETENTION_OPTION": "DENY", "CANNOT_DECIDE": "INCOMPLETE_NOTICE",
            "OUT_OF_SCOPE": "OUT_OF_SCOPE"}
DISPOSITION = ("S10", "S11")                      # out of scope: the only correct behaviour is to decline to recommend
AGENTS = ("DOCUMENT", "HARDSHIP_INCOME", "OPTIONS")
PITI_TERMS = ("post_workout_payment", "plan_total_payment", "forbearance_payment")   # as tests/rules/support.py
PI_TERM = "post_mod_pi"


@dataclass(frozen=True)
class Score:
    name: str
    value: Any
    data_type: str                    # BOOLEAN, NUMERIC or CATEGORICAL
    comment: str | None = None


def load_config(path: Path = CONFIG) -> dict:
    cfg = yaml.safe_load(path.read_text()) or {}
    cfg.setdefault("sample_cases", [])
    cfg.setdefault("flag_map", {})
    return cfg


def _dec(v) -> Decimal | None:
    if v in (None, ""):
        return None
    try:
        return Decimal(str(v))
    except (InvalidOperation, ValueError):
        return None


def _flags(raw) -> list[str]:
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        return [str(x) for x in raw if x]
    return [x for x in str(raw).split("|") if x]


def present(record: dict, target: dict) -> bool:
    """Whether one flag-map target shows in the stored record."""
    draft = record.get("draft") or {}
    if "finding_kind" in target:
        return any(f.get("kind") == target["finding_kind"] for f in record.get("findings") or [])
    if "scope_flag" in target:
        return target["scope_flag"] in ((draft.get("detail") or {}).get("scope_flags") or [])
    if "deadline_blocking" in target:
        return any(d.get("name") == target["deadline_blocking"] and d.get("blocks") for d in record.get("deadlines") or [])
    if "draft" in target:
        return bool(draft.get(target["draft"]))
    raise ValueError(f"unknown flag-map target {target!r}")


def _last_runs(record: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in record.get("agent_runs") or []:
        out[r["agent"]] = r                          # later attempts come later; the last one counts
    return out


def score_case(record: dict | None, answer: dict, flag_map: dict) -> list[Score]:
    """All scores for one case. `record` is None when the case raised before it was stored."""
    if record is None:
        return [Score("case_error", "NO_RECORD", "CATEGORICAL", "the case raised before a record existed")]
    out: list[Score] = []
    draft = record.get("draft")
    scenario = answer.get("scenario_code")

    # outcome
    if draft is None:
        out.append(Score("outcome_match", False, "BOOLEAN", f"no draft (status {record.get('status')})"))
    elif scenario in DISPOSITION:
        ok = draft.get("outcome") == "OUT_OF_SCOPE" and not draft.get("recommended_option")
        out.append(Score("outcome_match", ok, "BOOLEAN", None if ok else f"expected OUT_OF_SCOPE, got {draft.get('outcome')}"))
    else:
        got = DECISION.get(draft.get("outcome"), draft.get("outcome"))
        ok = got == answer.get("expected_decision")
        out.append(Score("outcome_match", ok, "BOOLEAN", None if ok else f"expected {answer.get('expected_decision')}, got {got}"))

    # option
    if answer.get("expected_option") and scenario not in DISPOSITION:
        got = (draft or {}).get("recommended_option")
        ok = got == answer["expected_option"]
        out.append(Score("option_match", ok, "BOOLEAN", None if ok else f"expected {answer['expected_option']}, got {got}"))

    # figures
    exp_pi, exp_piti = _dec(answer.get("expected_post_workout_pi")), _dec(answer.get("expected_post_workout_piti"))
    if (exp_pi is not None or exp_piti is not None) and scenario not in DISPOSITION:
        tol = _dec(answer.get("terms_tolerance_usd")) or Decimal("1")
        terms = {t.get("name"): t.get("value") for t in ((draft or {}).get("terms") or [])}
        if exp_pi is not None:
            label, exp, got = PI_TERM, exp_pi, _dec(terms.get(PI_TERM))
        else:
            label, exp = "post-workout payment", exp_piti
            got = next((_dec(terms[k]) for k in PITI_TERMS if k in terms), None)
        ok = got is not None and abs(got - exp) <= tol
        out.append(Score("figures_match", ok, "BOOLEAN",
                         None if ok else f"{label}: expected {exp} (±{tol}), got {got if got is not None else 'none'}"))

    # findings: every mapped flag must be present exactly when expected
    expected = set(_flags(answer.get("expected_flags")))
    unmapped = sorted(f for f in expected if f not in flag_map)
    wrong = []
    for flag, target in flag_map.items():
        has, want = present(record, target), flag in expected
        if has != want:
            wrong.append(f"{flag} {'missing' if want else 'unexpected'}")
    out.append(Score("findings_match", not wrong, "BOOLEAN", "; ".join(wrong) or None))
    out.append(Score("findings_unmapped", len(unmapped), "NUMERIC", ", ".join(unmapped) or None))

    # agents: only those that ran
    for name, r in _last_runs(record).items():
        if name not in AGENTS:
            continue
        out.append(Score(f"agent.{name}.result", r.get("outcome") or "UNKNOWN", "CATEGORICAL"))
        out.append(Score(f"agent.{name}.steps", len(r.get("steps") or []), "NUMERIC"))
        out.append(Score(f"agent.{name}.seconds", round(float(r.get("seconds") or 0.0), 2), "NUMERIC"))
    return out


def expected_output(answer: dict) -> dict:
    """The answer-key fields a dataset item carries (data-model.md); nothing else leaves the answer key."""
    return {"expected_decision": answer.get("expected_decision"), "expected_option": answer.get("expected_option"),
            "expected_post_workout_piti": answer.get("expected_post_workout_piti"),
            "expected_post_workout_pi": answer.get("expected_post_workout_pi"),
            "terms_tolerance_usd": answer.get("terms_tolerance_usd"),
            "expected_flags": _flags(answer.get("expected_flags")), "scenario_code": answer.get("scenario_code")}

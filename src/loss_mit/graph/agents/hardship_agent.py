"""The hardship and income agent (specs 005 and 006). Goal: establish the hardship type and status and the income this case is
evaluated on, and say what is unclear.

It is the only path for this step. It reads the hardship letter only as quoted, capped, untrusted data and answers with enums
and observation codes. The income figure comes from the calculation tool, never from the agent: the node takes it from the
tool result. The answer is accepted only if it agrees with that evidence (claims.check_hardship_answer)."""
from __future__ import annotations

from .answers import HardshipAnswer
from .claims import check_hardship_answer
from .config import load_observation_codes
from .loop import AgentResult, Limits, run_agent
from .registry import Toolbox

GOAL = "Establish the hardship type and status and the income this case is evaluated on, and say what is unclear."


def run_hardship_agent(*, case_id: str, run_no: int, tools, model, spec, clock=None) -> AgentResult:
    kw = {"clock": clock} if clock else {}
    codes = load_observation_codes()
    context = (f"Case {case_id}. In observations put ONLY codes from this list (or an empty list if nothing is unclear): "
               f"{', '.join(codes)}. Never write sentences there.")
    required = tuple(spec.required_tools)
    return run_agent(name="hardship_income", goal=GOAL, context=context, toolbox=Toolbox(spec.tools, tools, case_id, run_no),
                     answer_model=HardshipAnswer, model=model, limits=Limits(spec.max_steps, spec.time_limit_s),
                     answer_check=lambda a, ledger: check_hardship_answer(a, ledger, codes, required), **kw)

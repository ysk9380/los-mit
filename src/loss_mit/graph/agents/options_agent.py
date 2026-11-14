"""The options agent (specs 005 and 006). Goal: explain which workout options the case qualifies for and why, using the rules engine.

It is the only path for this step. It calls the rules engine through its tools; the node builds the draft (outcome,
recommended option, figures, rule references) from the engine's own results in the ledger, so the agent can never change them.
Its explanations are accepted only where every option, rule id, outcome and number matches those results
(claims.check_options_answer)."""
from __future__ import annotations

from .answers import OptionsAnswer
from .claims import check_options_answer
from .loop import AgentResult, Limits, run_agent
from .registry import Toolbox

GOAL = "Explain which workout options this case qualifies for and why, using the rules engine."


def run_options_agent(*, case_id: str, run_no: int, tools, model, spec, clock=None) -> AgentResult:
    kw = {"clock": clock} if clock else {}
    context = (f"Case {case_id}. Call evaluate_eligibility first, then compute_terms for the recommended option if there is one. "
               "Quote only rule ids and numbers the tools returned.")
    return run_agent(name="options", goal=GOAL, context=context, toolbox=Toolbox(spec.tools, tools, case_id, run_no),
                     answer_model=OptionsAnswer, model=model, limits=Limits(spec.max_steps, spec.time_limit_s),
                     answer_check=lambda a, ledger: check_options_answer(a, ledger), **kw)

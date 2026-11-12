"""The options agent (spec 005 US6). Goal: explain which workout options the case qualifies for and why, using the rules engine.

It may call the engine again as a tool, but it can never change the draft: the recommendation, eligibility and figures were
written from the engine's own result before it runs. Its explanations are kept only where every option, rule id, outcome and
number matches that result (validators.check_explanations); otherwise a templated sentence takes their place."""
from __future__ import annotations

from typing import Any, Callable, Optional

from .answers import OptionsAnswer
from .loop import AgentResult, Limits, run_agent
from .registry import Tool, Toolbox
from .validators import engine_facts

GOAL = "Explain which workout options this case qualifies for and why, using the rules engine."


def build_toolbox(elig: dict, terms_res: Optional[dict], rerun: dict[str, Callable[..., Any]], allowed: list[str]) -> Toolbox:
    def facts_of(e: dict, t: Optional[dict]) -> dict:
        f = engine_facts(e, t)
        return {"status": e.get("status"), "recommended_option": e.get("recommended_option"), "options": f["options"]}

    tools = {
        "get_eligibility_result": Tool("get_eligibility_result", lambda: facts_of(elig, terms_res),
                                       "The rules engine's eligibility result for this case: each option, its outcome and its rules."),
        "evaluate_eligibility": Tool("evaluate_eligibility", lambda: facts_of(rerun["eligibility"](), terms_res),
                                     "Run the rules engine's eligibility check again for this case."),
        "compute_terms": Tool("compute_terms", lambda option: [{"name": f["name"], "value": f["value"]} for f in rerun["terms"](option).get("figures", [])],
                              "Compute the terms (payment figures) of one option with the rules engine.", {"option": "string"}),
        "get_rule_version": Tool("get_rule_version", lambda: rerun["version"](), "The rule set (investor and version) in effect for this case."),
    }
    return Toolbox(allowed, tools)


def run_options_agent(*, case_id: str, elig: dict, terms_res: Optional[dict], rerun: dict, model, spec, clock=None) -> AgentResult:
    kw = {"clock": clock} if clock else {}
    names = ", ".join(o["option"] for o in engine_facts(elig, terms_res)["options"])
    return run_agent(name="options", goal=GOAL, context=f"Case {case_id}. Options to explain: {names}. Quote only rule ids and numbers the tools returned.",
                     toolbox=build_toolbox(elig, terms_res, rerun, spec.tools), answer_model=OptionsAnswer, model=model,
                     limits=Limits(spec.max_steps, spec.time_limit_s), **kw)

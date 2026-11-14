"""Shared by the three agent steps (spec 006): run an agent, record the attempt, and turn a failure into a stop.

There is no standard path: if the agent cannot finish, the step writes nothing but the attempt and the case stops
(`agent_stopped` node) until a reviewer re-runs it."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from loss_mit.audit.log import LogIntegrityError
from loss_mit.graph.agents.loop import AgentResult
from loss_mit.graph.llm import model_name_of

STOP_REASON = {"FELL_BACK_UNAVAILABLE": "MODEL_UNAVAILABLE", "FELL_BACK_INVALID": "INVALID_ANSWER",
               "STOPPED_UNSUPPORTED": "UNSUPPORTED_CLAIM", "STOPPED_STEPS": "STEP_LIMIT", "STOPPED_TIME": "TIME_LIMIT",
               "STOPPED_REPEAT": "REPEAT", "TOOLS_UNAVAILABLE": "TOOLS_UNAVAILABLE"}


@dataclass
class StepOutcome:
    result: AgentResult
    stop: Optional[dict]            # the value to put in graph state, or None when the agent completed


def run_agent_step(env, case_id: str, run_no: int, agent_row: str, agent_key: str, step: str,
                   runner: Callable[[object], AgentResult]) -> StepOutcome:
    """`runner(model)` runs the agent. On failure the attempt is recorded here and a stop is returned; on success the caller
    records the attempt (it knows the accepted claims)."""
    model = env.agent_model(agent_key)
    if model is None:
        result = AgentResult(outcome="FELL_BACK_UNAVAILABLE", model="none")
    elif env.tools is None:
        result = AgentResult(outcome="TOOLS_UNAVAILABLE", model=model_name_of(model))
    else:
        try:
            result = runner(model)
        except LogIntegrityError:
            raise
        except Exception:        # an agent failure never breaks the case: it stops it, visibly
            result = AgentResult(outcome="FELL_BACK_UNAVAILABLE", model=model_name_of(model))
    if result.outcome == "COMPLETED":
        return StepOutcome(result, None)
    rec = {"accepted": [], "rejected": [{"reason": r} for r in result.rejections]}
    env.store.put_agent_run(case_id, run_no, agent_row, result.model, result.outcome, result.steps, result.answer, rec, result.seconds)
    stop = {"agent": agent_row, "reason": STOP_REASON[result.outcome], "step": step}
    return StepOutcome(result, stop)

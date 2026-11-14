"""The document agent (specs 005 and 006). Goal: decide whether the case's document set is complete and usable.

It is the only path for this step. Its tools (served by the MCP tool server) return structure only: types, dates, counts,
"text withheld". It never sees raw document text. Its answer is lists of document types and fact names, and it is accepted
only if each list equals what the matching tool returned (claims.check_document_answer). The node builds the findings from
those tool results."""
from __future__ import annotations

from .answers import DocumentAnswer
from .claims import check_document_answer
from .loop import AgentResult, Limits, run_agent
from .registry import Toolbox

GOAL = "Decide whether this case's document set is complete and usable."


def run_document_agent(*, case_id: str, run_no: int, tools, model, spec, clock=None) -> AgentResult:
    kw = {"clock": clock} if clock else {}
    required = tuple(spec.required_tools)
    return run_agent(name="document", goal=GOAL, context=f"Case {case_id}.", toolbox=Toolbox(spec.tools, tools, case_id, run_no),
                     answer_model=DocumentAnswer, model=model, limits=Limits(spec.max_steps, spec.time_limit_s),
                     answer_check=lambda a, ledger: check_document_answer(a, ledger, required), **kw)

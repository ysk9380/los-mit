"""The StateGraph (contracts/graph.md; spec 006 adds agent_stopped). Edges are chosen by routing.py over typed state, never by model output.

`finalize` is entered only from route_decision or route_second. One checkpoint thread per run (case id, then
`case#n` for re-runs). Optional pipeline stages are listed in PIPELINE so a story adds a node without touching edges.
"""
from __future__ import annotations

import sqlite3
from typing import Callable

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from loss_mit.audit.wrap import node_scope

from . import routing
from .env import Env
from .nodes.agent_stopped import agent_stopped
from .nodes.await_documents import await_documents
from .nodes.checker import checker
from .nodes.clock import clock_step
from .nodes.documents import documents
from .nodes.finalize import finalize
from .nodes.hardship_income import hardship_income
from .nodes.intake import intake
from .nodes.letters import letters
from .nodes.options import options
from .nodes.review import review, second_review
from .state import CaseState

NODES: dict[str, Callable] = {
    "intake": intake, "documents": documents, "await_documents": await_documents,
    "hardship_income": hardship_income, "options": options, "letters": letters, "checker": checker, "review": review, "second_review": second_review,
    "finalize": finalize, "agent_stopped": agent_stopped,
}
# stages between options and review, in order; letters and the checker are added here in their story phases
PIPELINE_AFTER_OPTIONS: list[str] = ["letters", "checker"]


def _trace_step_done() -> None:
    """Tell the optional tracer the node's own work is done. A view only; never raises, never touches the audit log."""
    try:
        from loss_mit import tracing
        tracing.current().step_done()
    except Exception:
        pass


def _wrap(name: str, fn: Callable, env: Env):
    def run(state: CaseState):
        step = int(state.get("step", 0))
        with node_scope(env.log, state["case_id"], state["run_no"], step, name, env.source_log):
            update = dict(fn(state, env) or {})
            _trace_step_done()                      # the agent span closes before the clock's own calls (spec 007)
            clock_step({**state, **update}, env)   # plain code after every step (FR-018)
        update["step"] = step + 1
        return update
    run.__name__ = name
    return run


def thread_id(case_id: str, run_no: int) -> str:
    return case_id if run_no == 1 else f"{case_id}#{run_no}"


def build_graph(env: Env, checkpoint_path: str):
    g = StateGraph(CaseState)
    for name, fn in NODES.items():
        g.add_node(name, _wrap(name, fn, env))
    chain = ["letters", *[n for n in PIPELINE_AFTER_OPTIONS if n != "letters"], "review"]
    g.add_edge(START, "intake")
    g.add_edge("intake", "documents")
    g.add_conditional_edges("documents", routing.route_after_documents,
                            {"await_documents": "await_documents", "hardship_income": "hardship_income", "agent_stopped": "agent_stopped"})
    g.add_edge("await_documents", "documents")
    g.add_conditional_edges("hardship_income", routing.route_after_hardship, {"options": "options", "agent_stopped": "agent_stopped"})
    g.add_conditional_edges("options", routing.route_after_options, {"letters": "letters", "agent_stopped": "agent_stopped"})
    g.add_conditional_edges("agent_stopped", routing.route_after_stop,
                            {"documents": "documents", "hardship_income": "hardship_income", "options": "options"})
    for a, b in zip(chain, chain[1:]):
        g.add_edge(a, b)
    g.add_conditional_edges("review", routing.route_decision,
                            {"review": "review", "second_review": "second_review", "finalize": "finalize"})
    g.add_conditional_edges("second_review", routing.route_second, {"finalize": "finalize", "review": "review"})
    g.add_conditional_edges("finalize", lambda s: END if s.get("final_ok") else "review", {END: END, "review": "review"})
    conn = sqlite3.connect(checkpoint_path, check_same_thread=False)
    return g.compile(checkpointer=SqliteSaver(conn)), conn

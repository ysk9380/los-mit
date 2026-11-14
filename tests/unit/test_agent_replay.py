"""An agent run replays from the audit log with no model (spec 005 T006)."""
import itertools

import pytest
from pydantic import BaseModel

from loss_mit.audit.log import AuditLog
from loss_mit.audit.wrap import audited, node_scope
from loss_mit.graph.agents.loop import Limits, run_agent
from loss_mit.graph.agents.registry import Toolbox
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures.fake_tools import FakeToolClient, Tool


class Answer(BaseModel):
    model_config = {"extra": "forbid"}
    found: list[str]


def turn(*calls, content=""):
    return {"content": content, "tool_calls": list(calls)}


def c(name, **a):
    return {"name": name, "args": a}


@audited("inner_lookup")
def inner_lookup(k):
    return {"k": k}


def make_box():
    # a tool that itself makes an audited call: nested keys must not shift later calls when replayed
    return Toolbox(["echo", "nested", "later"], FakeToolClient({
        "echo": Tool("echo", lambda x: {"echo": x}, "Echo.", {"x": "string"}),
        "nested": Tool("nested", lambda: {"a": inner_lookup(1), "b": inner_lookup(2)}, "Nested.", {}),
        "later": Tool("later", lambda: {"later": True}, "Later.", {})}), "C1", 1)


def run(log, model, source=None, clock=None, limits=Limits(max_steps=10, time_limit_s=1000)):
    kw = {"clock": clock} if clock else {}
    with node_scope(log, "C1", 1, 0, "documents", source=source):
        return run_agent(name="document", goal="g", toolbox=make_box(), answer_model=Answer, model=model, limits=limits, **kw)


def boom_model():
    def policy(messages, names):
        raise AssertionError("replay must not call the model")
    return FakeAgentModel(policy=policy)


def test_replay_reproduces_steps_results_answer_and_outcome_without_the_model(tmp_path):
    live_log, replay_log = AuditLog(tmp_path / "live.db"), AuditLog(tmp_path / "replay.db")
    live = run(live_log, FakeAgentModel(turns=[turn(c("nested"), content="one"), turn(c("later")), turn(c("echo", x="z")),
                                                turn(c("submit_answer", found=["a"]))]))
    replayed = run(replay_log, boom_model(), source=live_log)
    assert (replayed.outcome, replayed.answer) == (live.outcome, live.answer) == ("COMPLETED", {"found": ["a"]})
    strip = lambda r: [{k: v for k, v in s.items()} for s in r.steps]  # noqa: E731
    assert strip(replayed) == strip(live)
    assert [s["result_summary"] for s in replayed.steps] == [s["result_summary"] for s in live.steps]
    assert live.steps[0]["tool"] == "nested" and live.steps[1]["tool"] == "later"      # the call after the nested one is right


def test_a_run_stopped_for_time_stops_at_the_same_step_on_replay(tmp_path):
    live_log, replay_log = AuditLog(tmp_path / "live.db"), AuditLog(tmp_path / "replay.db")
    ticks = itertools.count(0, 100)
    turns = [turn(c("echo", x=str(i))) for i in range(10)]
    live = run(live_log, FakeAgentModel(turns=turns), clock=lambda: next(ticks), limits=Limits(max_steps=10, time_limit_s=250))
    assert live.outcome == "STOPPED_TIME"
    # during replay the clock never trips: only the logged AGENT_STOP can stop it at the same place
    replayed = run(replay_log, boom_model(), source=live_log, clock=lambda: 0.0, limits=Limits(max_steps=10, time_limit_s=250))
    assert replayed.outcome == "STOPPED_TIME" and [s["tool"] for s in replayed.steps] == [s["tool"] for s in live.steps]


def test_a_fallback_after_the_model_failed_replays_as_a_fallback(tmp_path):
    live_log, replay_log = AuditLog(tmp_path / "live.db"), AuditLog(tmp_path / "replay.db")

    def policy(messages, names):
        raise ConnectionError("down")
    live = run(live_log, FakeAgentModel(policy=policy))
    replayed = run(replay_log, boom_model(), source=live_log)
    assert live.outcome == replayed.outcome == "FELL_BACK_UNAVAILABLE"


def test_a_missing_log_entry_stops_the_replay_with_an_integrity_error(tmp_path):
    from loss_mit.audit.log import LogIntegrityError
    live_log, replay_log = AuditLog(tmp_path / "live.db"), AuditLog(tmp_path / "replay.db")
    with pytest.raises(LogIntegrityError):
        run(replay_log, boom_model(), source=live_log)       # nothing was logged, so nothing can be served

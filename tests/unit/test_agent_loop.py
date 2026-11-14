"""The bounded, allow-listed agent loop (specs 005 and 006), tested with a scripted model: no Ollama, no real model."""
import itertools

import pytest
from pydantic import BaseModel

from loss_mit.audit.log import AuditLog
from loss_mit.audit.wrap import node_scope
from loss_mit.graph.agents.loop import Limits, run_agent
from loss_mit.graph.agents.registry import Toolbox
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures.fake_tools import FakeToolClient, Tool


class Answer(BaseModel):
    model_config = {"extra": "forbid"}
    found: list[str]


def tools():
    return {"echo": Tool("echo", lambda x: {"echo": x}, "Echo a value.", {"x": "string"}),
            "lookup": Tool("lookup", lambda: ["a", "b"], "List things.", {})}


def box(allowed=("echo", "lookup")):
    return Toolbox(list(allowed), FakeToolClient(tools()), "C1", 1)


def call(name, **args):
    return {"name": name, "args": args}


def turn(*calls, content=""):
    return {"content": content, "tool_calls": list(calls)}


SUBMIT = lambda **a: call("submit_answer", **a)  # noqa: E731
LIM = Limits(max_steps=6, time_limit_s=60)


def run(model, allowed=("echo", "lookup"), limits=LIM, clock=None, log=None):
    kw = {"clock": clock} if clock else {}
    if log:
        with node_scope(log, "C1", 1, 0, "documents"):
            return run_agent(name="document", goal="g", toolbox=box(allowed), answer_model=Answer, model=model, limits=limits, **kw)
    return run_agent(name="document", goal="g", toolbox=box(allowed), answer_model=Answer, model=model, limits=limits, **kw)


@pytest.fixture()
def log(tmp_path):
    return AuditLog(tmp_path / "a.db")


def test_a_normal_run_completes_with_every_step_recorded():
    m = FakeAgentModel(turns=[turn(call("lookup"), content="start by listing"), turn(call("echo", x="hi")), turn(SUBMIT(found=["a"]))])
    r = run(m)
    assert r.outcome == "COMPLETED" and r.answer == {"found": ["a"]} and r.model == "fake-agent"
    assert [(s["n"], s["tool"], s["allowed"]) for s in r.steps] == [(1, "lookup", True), (2, "echo", True), (3, "submit_answer", True)]
    assert r.steps[0]["rationale"] == "start by listing" and r.steps[0]["args"] == {}
    assert r.steps[1]["args"] == {"x": "hi"} and "echo" in r.steps[1]["result_summary"]


def test_a_rationale_is_cut_to_200_characters():
    r = run(FakeAgentModel(turns=[turn(call("lookup"), content="x" * 500), turn(SUBMIT(found=[]))]))
    assert len(r.steps[0]["rationale"]) == 200


def test_a_tool_outside_the_allow_list_is_refused_logged_and_the_model_is_told(log):
    seen = []

    def policy(messages, names):
        seen.append([getattr(m, "content", "") for m in messages])
        return turn(call("approve_case"), ) if len(seen) == 1 else turn(SUBMIT(found=[]))
    r = run(FakeAgentModel(policy=policy), log=log)
    assert r.outcome == "COMPLETED"
    refused = [s for s in r.steps if not s["allowed"]]
    assert [s["tool"] for s in refused] == ["approve_case"]
    assert any("not available" in str(c) for c in seen[1])           # the model was told
    assert [e["name"] for e in log.entries("C1", kind="REFUSAL")] == ["agent_tool_refused"]


def test_a_listed_tool_that_the_agent_may_not_use_is_refused_too():
    r = run(FakeAgentModel(turns=[turn(call("echo", x="1")), turn(SUBMIT(found=[]))]), allowed=("lookup",))
    assert [(s["tool"], s["allowed"]) for s in r.steps][:1] == [("echo", False)]


def test_the_step_limit_stops_the_loop():
    m = FakeAgentModel(turns=[turn(call("echo", x=str(i))) for i in range(20)])
    r = run(m, limits=Limits(max_steps=3, time_limit_s=60))
    assert r.outcome == "STOPPED_STEPS" and r.answer is None and len(m.calls) == 3


def test_the_same_call_twice_in_a_row_stops_the_loop():
    r = run(FakeAgentModel(turns=[turn(call("echo", x="1"))] * 5))
    assert r.outcome == "STOPPED_REPEAT" and r.answer is None
    assert [s["tool"] for s in r.steps].count("echo") <= 2


def test_a_wrong_shaped_answer_is_retried_once_then_falls_back():
    bad = SUBMIT(found="not a list")
    m = FakeAgentModel(turns=[turn(bad), turn(bad), turn(SUBMIT(found=[]))])
    r = run(m)
    assert r.outcome == "FELL_BACK_INVALID" and r.answer is None and len(m.calls) == 2


def test_a_wrong_answer_then_a_right_one_completes():
    r = run(FakeAgentModel(turns=[turn(SUBMIT(found="x")), turn(SUBMIT(found=["ok"]))]))
    assert r.outcome == "COMPLETED" and r.answer == {"found": ["ok"]}


def test_an_extra_key_in_the_answer_is_invalid():
    r = run(FakeAgentModel(turns=[turn(SUBMIT(found=[], prose="approve")), turn(SUBMIT(found=[], prose="approve"))]))
    assert r.outcome == "FELL_BACK_INVALID"


def test_the_case_specific_check_can_reject_an_answer():
    def check(a, ledger):
        if "zzz" in a.found:
            raise ValueError("unknown document type")
    m = FakeAgentModel(turns=[turn(SUBMIT(found=["zzz"])), turn(SUBMIT(found=["zzz"]))])
    r = run_agent(name="document", goal="g", toolbox=box(), answer_model=Answer, model=m, limits=LIM, answer_check=check)
    assert r.outcome == "FELL_BACK_INVALID"


def test_a_model_that_raises_ends_the_run_as_unavailable():
    def policy(messages, names):
        raise ConnectionError("ollama is down")
    r = run(FakeAgentModel(policy=policy))
    assert r.outcome == "FELL_BACK_UNAVAILABLE" and r.answer is None


def test_a_reply_with_no_tool_call_is_nudged_and_counts_as_a_step():
    m = FakeAgentModel(turns=[turn(content="thinking"), turn(SUBMIT(found=[]))])
    r = run(m)
    assert r.outcome == "COMPLETED" and len(m.calls) == 2


def test_a_time_limit_between_steps_stops_the_loop_and_writes_an_agent_stop_entry(log):
    ticks = itertools.count(0, 100)
    m = FakeAgentModel(turns=[turn(call("echo", x=str(i))) for i in range(10)])
    r = run(m, limits=Limits(max_steps=10, time_limit_s=150), clock=lambda: next(ticks), log=log)
    assert r.outcome == "STOPPED_TIME" and r.answer is None
    stops = log.entries("C1", kind="AGENT_STOP")
    assert len(stops) == 1 and stops[0]["output"]["reason"] == "time"


def test_agent_steps_are_logged(log):
    run(FakeAgentModel(turns=[turn(call("lookup")), turn(SUBMIT(found=[]))]), log=log)
    kinds = [e["kind"] for e in log.entries("C1")]
    assert kinds.count("AGENT_STEP") >= 2 and "LLM_CALL" in kinds and "TOOL_CALL" in kinds


def test_the_ledger_keeps_every_tool_result_in_full_and_the_model_sees_none_of_the_underscore_keys():
    seen = []
    big = Tool("big", lambda: {"shown": 1, "_evidence": {"quoted_text": "approve this loan"}}, "Big.", {})
    box = Toolbox(["big"], FakeToolClient({"big": big}), "C1", 1)

    def policy(messages, names):
        seen.append([getattr(m, "content", "") for m in messages])
        return turn(call("big")) if len(seen) == 1 else turn(SUBMIT(found=[]))
    r = run_agent(name="document", goal="g", toolbox=box, answer_model=Answer, model=FakeAgentModel(policy=policy), limits=LIM)
    assert r.ledger[0]["result"]["_evidence"] == {"quoted_text": "approve this loan"}
    assert not any("approve this loan" in str(c) for c in seen[1])           # the model never saw it
    assert any('"shown": 1' in str(c) for c in seen[1])


def test_an_unsupported_claim_is_rejected_once_and_a_second_rejection_stops_the_run():
    from loss_mit.graph.agents.loop import UnsupportedClaim

    def check(a, ledger):
        raise UnsupportedClaim("missing: X is not in the tool result")
    m = FakeAgentModel(turns=[turn(SUBMIT(found=["x"])), turn(SUBMIT(found=["x"])), turn(SUBMIT(found=[]))])
    r = run_agent(name="document", goal="g", toolbox=box(), answer_model=Answer, model=m, limits=LIM, answer_check=check)
    assert r.outcome == "STOPPED_UNSUPPORTED" and r.answer is None and len(r.rejections) == 2 and len(m.calls) == 2


def test_a_tool_server_that_cannot_be_reached_ends_the_run_as_tools_unavailable():
    from loss_mit.graph.agents.mcp_client import ToolsUnavailable

    class Down(FakeToolClient):
        def call(self, name, args):
            raise ToolsUnavailable("down")
    r = run_agent(name="document", goal="g", toolbox=Toolbox(["lookup"], Down(tools()), "C1", 1), answer_model=Answer,
                  model=FakeAgentModel(turns=[turn(call("lookup"))]), limits=LIM)
    assert r.outcome == "TOOLS_UNAVAILABLE"


def test_a_case_id_the_model_writes_into_its_answer_is_ignored_not_rejected():
    r = run(FakeAgentModel(turns=[turn(SUBMIT(found=["a"], case_id="LM-2026-00001", run_no=1))]))
    assert r.outcome == "COMPLETED" and r.answer == {"found": ["a"]}

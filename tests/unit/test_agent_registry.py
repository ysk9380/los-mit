"""The toolbox and the allow-lists (spec 005 T008)."""
import pytest

from loss_mit.graph.agents.config import AGENT_NAMES, load_agents_config
from loss_mit.graph.agents.registry import Tool, Toolbox, summarize

FORBIDDEN = ("approve", "deny", "final", "send", "decide", "letter_edit", "record_decision", "update_run", "save_letter")


def test_no_agent_is_configured_with_a_tool_that_can_decide_or_send():
    cfg = load_agents_config()
    for agent in AGENT_NAMES:
        for tool in cfg.spec(agent).tools:
            assert not any(f in tool.lower() for f in FORBIDDEN), (agent, tool)


def test_every_agent_has_a_tool_list_a_step_limit_and_a_time_limit():
    cfg = load_agents_config()
    for agent in AGENT_NAMES:
        s = cfg.spec(agent)
        assert s.tools and s.max_steps > 0 and s.time_limit_s > 0


def test_the_global_switch_turns_every_agent_off(monkeypatch):
    monkeypatch.setenv("LOSS_MIT_AGENTS", "off")
    cfg = load_agents_config()
    assert not any(cfg.enabled(a) for a in AGENT_NAMES)
    monkeypatch.setenv("LOSS_MIT_AGENTS", "on")
    assert all(load_agents_config().enabled(a) for a in AGENT_NAMES)


def test_an_allow_list_naming_a_missing_tool_is_a_configuration_error():
    with pytest.raises(ValueError):
        Toolbox(["nope"], {})


def test_only_allowed_tools_are_offered_to_the_model_and_a_refusal_has_no_effect():
    ran = []
    t = {"a": Tool("a", lambda: ran.append("a") or {"ok": 1}, "A.", {}), "b": Tool("b", lambda: ran.append("b") or {}, "B.", {})}
    box = Toolbox(["a"], t)
    assert [s["function"]["name"] for s in box.specs()] == ["a"]
    assert box.call("b", {}) == (False, {"refused": "The tool 'b' is not available to you."})
    assert box.call("approve_case", {}) [0] is False
    assert ran == []
    assert box.call("a", {}) == (True, {"ok": 1}) and ran == ["a"]


def test_a_failing_tool_or_bad_arguments_return_an_error_result_not_an_exception():
    box = Toolbox(["a"], {"a": Tool("a", lambda x: x, "A.", {"x": "string"})})
    allowed, out = box.call("a", {"wrong": 1})
    assert allowed and "error" in out


def test_summaries_are_short():
    assert len(summarize({"k": "v" * 500})) <= 160


def test_arguments_a_tool_does_not_declare_are_ignored():
    box = Toolbox(["a", "b"], {"a": Tool("a", lambda: {"ok": 1}, "A.", {}), "b": Tool("b", lambda x: {"x": x}, "B.", {"x": "string"})})
    assert box.call("a", {"case_id": "LM-1"}) == (True, {"ok": 1})
    assert box.call("b", {"x": "1", "case_id": "LM-1"}) == (True, {"x": "1"})

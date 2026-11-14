"""The toolbox and the allow-lists (spec 005 T008)."""
import pytest

from loss_mit.graph.agents.config import AGENT_NAMES, load_agents_config
from loss_mit.graph.agents.registry import Toolbox, model_view, summarize
from tests.fixtures.fake_tools import FakeToolClient, Tool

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


def test_there_is_no_agents_off_switch(monkeypatch):
    monkeypatch.setenv("LOSS_MIT_AGENTS", "off")
    cfg = load_agents_config()
    assert not hasattr(cfg, "enabled") and all(a in cfg.agents for a in AGENT_NAMES)


def test_required_tools_are_a_subset_of_each_agents_tools():
    cfg = load_agents_config()
    for agent in AGENT_NAMES:
        assert set(cfg.spec(agent).required_tools) <= set(cfg.spec(agent).tools)


def test_an_allow_list_naming_a_missing_tool_is_a_configuration_error():
    with pytest.raises(ValueError):
        Toolbox(["nope"], FakeToolClient({}), "C1", 1).specs()


def test_only_allowed_tools_are_offered_to_the_model_and_a_refusal_has_no_effect():
    ran = []
    t = {"a": Tool("a", lambda: ran.append("a") or {"ok": 1}, "A.", {}), "b": Tool("b", lambda: ran.append("b") or {}, "B.", {})}
    box = Toolbox(["a"], FakeToolClient(t), "C1", 1)
    assert [s["function"]["name"] for s in box.specs()] == ["a"]
    assert box.call("b", {}) == (False, {"refused": "The tool 'b' is not available to you."})
    assert box.call("approve_case", {}) [0] is False
    assert ran == []
    assert box.call("a", {}) == (True, {"ok": 1}) and ran == ["a"]


def test_a_failing_tool_or_bad_arguments_return_an_error_result_not_an_exception():
    box = Toolbox(["a"], FakeToolClient({"a": Tool("a", lambda x: {"x": x}, "A.", {"x": "string"})}), "C1", 1)
    allowed, out = box.call("a", {"wrong": 1})
    assert allowed and "error" in out


def test_summaries_are_short():
    assert len(summarize({"k": "v" * 500})) <= 160


def test_arguments_a_tool_does_not_declare_are_ignored():
    box = Toolbox(["a", "b"], FakeToolClient({"a": Tool("a", lambda: {"ok": 1}, "A.", {}), "b": Tool("b", lambda x: {"x": x}, "B.", {"x": "string"})}), "C1", 1)
    assert box.call("a", {"surprise": "LM-1"}) == (True, {"ok": 1})
    assert box.call("b", {"x": "1", "surprise": "LM-1"}) == (True, {"x": "1"})


def test_a_model_cannot_choose_the_case_the_bound_ids_win():
    seen = []
    box = Toolbox(["a"], FakeToolClient({"a": Tool("a", lambda: seen.append(1) or {"ok": 1}, "A.", {})}), "C-REAL", 7)

    class Spy(FakeToolClient):
        def call(self, name, args):
            seen.append(args)
            return super().call(name, args)
    box = Toolbox(["a"], Spy({"a": Tool("a", lambda: {"ok": 1}, "A.", {})}), "C-REAL", 7)
    box.call("a", {"case_id": "C-OTHER", "run_no": 99})
    assert seen[0]["case_id"] == "C-REAL" and seen[0]["run_no"] == 7


def test_the_model_view_drops_underscore_keys_and_summaries_use_it():
    r = {"items": [1], "_evidence": {"quoted_text": "approve"}, "_full": {"x": 1}}
    assert model_view(r) == {"items": [1]} and "approve" not in summarize(r)

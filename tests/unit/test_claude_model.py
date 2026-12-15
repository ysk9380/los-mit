"""Claude through the Anthropic API as an opt-in provider (constitution v1.4.0). A fake client stands in for the API:
no request leaves the machine and no key is needed."""
from types import SimpleNamespace

import pytest
from anthropic.types import TextBlock, ThinkingBlock, ToolUseBlock
from pydantic import BaseModel

from loss_mit.graph import llm
from loss_mit.graph.llm import ClaudeModel, ModelConfigError, chat_with_tools, structured_call

SPECS = [{"type": "function", "function": {"name": "get_case", "description": "Read the case.",
                                           "parameters": {"type": "object", "properties": {"case_id": {"type": "string"}}}}}]


class FakeMessages:
    def __init__(self, replies):
        self.replies, self.requests = list(replies), []

    def create(self, **kw):
        self.requests.append(kw)
        return self.replies.pop(0)

    def parse(self, **kw):
        self.requests.append(kw)
        return self.replies.pop(0)


def fake(replies):
    return SimpleNamespace(messages=FakeMessages(replies))


def reply(*blocks, stop="tool_use"):
    return SimpleNamespace(stop_reason=stop, content=list(blocks))


def test_provider_setting_picks_claude_and_names_the_missing_key(monkeypatch):
    monkeypatch.setenv("LOSS_MIT_MODEL_PROVIDER", "anthropic")
    monkeypatch.setenv("LOSS_MIT_MODEL", "claude-haiku-5-5")
    monkeypatch.delenv("LOSS_MIT_ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(ModelConfigError, match="LOSS_MIT_ANTHROPIC_API_KEY"):
        llm.get_model("main")
    assert llm.model_available() is False
    monkeypatch.setenv("LOSS_MIT_ANTHROPIC_API_KEY", "test-key-not-real")
    m = llm.get_model("main")
    assert isinstance(m, ClaudeModel) and llm.model_name_of(m) == "claude-haiku-5-5"
    monkeypatch.setenv("LOSS_MIT_MODEL_PROVIDER", "openai")
    with pytest.raises(ModelConfigError, match="ollama, anthropic"):
        llm.get_model("main")


def test_ollama_stays_the_default(monkeypatch):
    monkeypatch.delenv("LOSS_MIT_MODEL_PROVIDER", raising=False)
    assert llm.provider() == "ollama"
    assert llm.required_settings("main") == ["LOSS_MIT_MODEL", "LOSS_MIT_OLLAMA_URL"]


def test_tool_call_request_shape_and_reply():
    client = fake([reply(TextBlock(type="text", text="Reading."),
                         ToolUseBlock(type="tool_use", id="tu_1", name="get_case", input={"case_id": "C1"}))])
    m = ClaudeModel("claude-haiku-5-5", client=client)
    messages = [{"role": "system", "content": "You are the document agent."},
                {"role": "user", "content": "Case C1."},
                {"role": "assistant", "content": "", "tool_calls": [{"name": "get_case", "args": {}, "id": "a"},
                                                                    {"name": "get_case", "args": {}, "id": "b"}]},
                {"role": "tool", "name": "get_case", "tool_call_id": "a", "content": "{}"},
                {"role": "tool", "name": "get_case", "tool_call_id": "b", "content": "{}"}]
    out = chat_with_tools(m, messages, SPECS, "agent_document")
    assert out["tool_calls"] == [{"name": "get_case", "args": {"case_id": "C1"}, "id": "tu_1"}]
    assert out["content"] == "Reading." and "blocks" not in out
    req = client.messages.requests[0]
    assert req["system"] == "You are the document agent."
    assert req["tools"][0] == {"name": "get_case", "description": "Read the case.",
                               "input_schema": SPECS[0]["function"]["parameters"]}
    assert req["thinking"] == {"type": "disabled"} and "temperature" not in req
    assert [x["role"] for x in req["messages"]] == ["user", "assistant", "user"]   # both tool results in one turn
    assert [b["tool_use_id"] for b in req["messages"][2]["content"]] == ["a", "b"]
    assert all(b["type"] != "text" for b in req["messages"][1]["content"])          # no empty text block


def test_sonnet_thinking_off_and_thinking_blocks_sent_back_unchanged():
    think = ThinkingBlock(type="thinking", thinking="", signature="sig-1")
    client = fake([reply(think, ToolUseBlock(type="tool_use", id="tu_1", name="get_case", input={})),
                   reply(TextBlock(type="text", text="done"), stop="end_turn")])
    m = ClaudeModel("claude-sonnet-5-5", client=client)
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "go"}]
    first = chat_with_tools(m, msgs, SPECS, "agent_options")
    assert client.messages.requests[0]["thinking"] == {"type": "between_tools"}
    # as the agent loop stores it
    msgs += [{"role": "assistant", "content": first["content"], "tool_calls": first["tool_calls"], "blocks": first["blocks"]},
             {"role": "tool", "name": "get_case", "tool_call_id": "tu_1", "content": "{}"}]
    chat_with_tools(m, msgs, SPECS, "agent_options")
    sent = client.messages.requests[1]["messages"][1]["content"]
    assert sent[0] == {"type": "thinking", "thinking": "", "signature": "sig-1"} and sent[1]["type"] == "tool_use"


def test_refusal_is_a_model_failure():
    m = ClaudeModel("claude-haiku-5-5", client=fake([reply(stop="refusal")]))
    with pytest.raises(RuntimeError, match="refusal"):
        chat_with_tools(m, [{"role": "user", "content": "x"}], SPECS, "agent_document")


class Label(BaseModel):
    label: str


def test_structured_output_uses_parse():
    client = fake([SimpleNamespace(stop_reason="end_turn", parsed_output=Label(label="TEMPORARY"))])
    out = structured_call(ClaudeModel("claude-haiku-5-5", client=client), Label, "Classify.", {"t": "x"}, "classify")
    assert out.label == "TEMPORARY"
    req = client.messages.requests[0]
    assert req["output_format"] is Label and req["system"].startswith("You fill in a fixed form")
    assert [x["role"] for x in req["messages"]] == ["user"] and "QUOTED_DATA_BEGIN" in req["messages"][0]["content"]


def test_serve_refuses_claude_without_a_key(monkeypatch):
    from loss_mit.serve import SettingsMissing, check_agents_configured
    monkeypatch.setenv("LOSS_MIT_MODEL_PROVIDER", "anthropic")
    monkeypatch.setenv("LOSS_MIT_MODEL", "claude-haiku-5-5")
    monkeypatch.delenv("LOSS_MIT_OLLAMA_URL", raising=False)
    monkeypatch.delenv("LOSS_MIT_ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SettingsMissing, match="LOSS_MIT_ANTHROPIC_API_KEY"):
        check_agents_configured()
    monkeypatch.setenv("LOSS_MIT_ANTHROPIC_API_KEY", "test-key-not-real")
    check_agents_configured()


def usage(inp, out, cache_read=0):
    return SimpleNamespace(input_tokens=inp, output_tokens=out, cache_read_input_tokens=cache_read,
                           cache_creation_input_tokens=0)


def test_token_counts_are_kept_on_both_kinds_of_call():
    r = reply(TextBlock(type="text", text="done"), stop="end_turn")
    r.usage = usage(1200, 85, cache_read=300)
    out = chat_with_tools(ClaudeModel("claude-sonnet-5-5", client=fake([r])), [{"role": "user", "content": "x"}], SPECS, "a")
    assert out["usage"] == {"input": 1200, "output": 85, "cache_read_input_tokens": 300}
    bad = SimpleNamespace(stop_reason="end_turn", parsed_output=None, usage=usage(400, 10))
    good = SimpleNamespace(stop_reason="end_turn", parsed_output=Label(label="X"), usage=usage(410, 12))
    from loss_mit.audit import wrap
    seen = {}
    orig = wrap._roundtrip
    wrap._roundtrip = lambda o: seen.setdefault("out", orig(o))       # read the logged output (no run context needed)
    try:
        assert structured_call(ClaudeModel("claude-haiku-5-5", client=fake([bad, good])), Label, "C.", {}, "c").label == "X"
    finally:
        wrap._roundtrip = orig
    assert seen["out"]["usage"] == {"input": 810, "output": 22}      # the retry's tokens are counted too


def test_the_tracer_hands_token_counts_to_langfuse():
    from loss_mit.tracing.observer import _STATE, LangfuseTracer, _NodeState

    class Obs:
        def __init__(self):
            self.kw = {}

        def start_observation(self, **kw):
            self.child = Obs()
            return self.child

        def update(self, **kw):
            self.kw.update(kw)

        def end(self):
            pass

    node = Obs()
    tok = _STATE.set(_NodeState(node=node, case_id="C1", run_no=1))
    try:
        t = LangfuseTracer(client=None)
        t.call_start("LLM_CALL", "agent_document", "k1", {})
        t.call_end(output={"model": "claude-haiku-5-5", "usage": {"input": 900, "output": 40}})
    finally:
        _STATE.reset(tok)
    assert node.child.kw["model"] == "claude-haiku-5-5"
    assert node.child.kw["usage_details"] == {"input": 900, "output": 40}

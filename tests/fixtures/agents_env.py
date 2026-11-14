"""Test helper (spec 006): build an Env whose agents run on a scripted model and an in-memory MCP tool server over the same
workflow store. Existing tests keep running because `model=None` (the old "no model, standard path") now means the scripted
"perfect" agent model; use NO_MODEL to get no model at all (the case then stops with MODEL_UNAVAILABLE)."""
from loss_mit.graph.agents.mcp_client import McpToolClient
from loss_mit.graph.env import Env
from loss_mit.graph.llm import FakeAgentModel
from loss_mit.mcp_server.server import ToolContext, build_app

from tests.fixtures import agent_scripts as A

_DEFAULT = object()
NO_MODEL = object()
NO_TOOLS = object()


def in_process_tools(store) -> McpToolClient:
    """An MCP client talking in memory to the real tool server, reading the given store."""
    return McpToolClient.in_memory(build_app(ToolContext.from_env(store=store)))


def make_env(store, log, model=_DEFAULT, tools=_DEFAULT, **kw) -> Env:
    if model is _DEFAULT or model is None:
        model = FakeAgentModel(policy=A.perfect_all())
    elif model is NO_MODEL:
        model = None
    if tools is _DEFAULT:
        tools = in_process_tools(store)
    elif tools is NO_TOOLS:
        tools = None
    return Env(store=store, log=log, model=model, tools=tools, **kw)

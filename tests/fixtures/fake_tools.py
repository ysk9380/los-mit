"""A stand-in for the MCP client in loop, registry and replay unit tests: plain Python tools, same interface as McpToolClient."""
from dataclasses import dataclass, field
from typing import Any, Callable

from loss_mit.graph.agents.mcp_client import BOUND


@dataclass
class Tool:
    name: str
    fn: Callable[..., Any]
    description: str
    params: dict[str, str] = field(default_factory=dict)      # parameter name -> JSON type


class FakeToolClient:
    def __init__(self, tools: dict[str, Tool]):
        self.tools = tools

    def params(self, name):
        t = self.tools.get(name)
        return None if t is None else set(t.params)

    def specs(self, allowed):
        missing = [n for n in allowed if n not in self.tools]
        if missing:
            raise ValueError(f"the tool server has no tool named: {', '.join(missing)}")
        return [{"type": "function", "function": {"name": n, "description": self.tools[n].description, "parameters": {
            "type": "object", "properties": {k: {"type": v} for k, v in self.tools[n].params.items()},
            "required": list(self.tools[n].params)}}} for n in allowed]

    def call(self, name, args):
        out = self.tools[name].fn(**{k: v for k, v in args.items() if k not in BOUND})
        return out if isinstance(out, dict) else {"items": out}

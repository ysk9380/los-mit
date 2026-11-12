"""The agent toolbox (spec 005). An agent may call only the tools in its allow-list; anything else is refused, logged as a
REFUSAL, and the model is told. A tool that fails returns an error result to the model rather than breaking the run."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from loss_mit.audit.log import LogIntegrityError
from loss_mit.audit.wrap import call_audited, log_event

SUMMARY_CHARS = 160


@dataclass
class Tool:
    name: str
    fn: Callable[..., Any]
    description: str
    params: dict[str, str] = field(default_factory=dict)   # parameter name -> JSON type

    def spec(self) -> dict:
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": {
            "type": "object", "properties": {k: {"type": v} for k, v in self.params.items()}, "required": list(self.params)}}}


def summarize(result: Any) -> str:
    text = json.dumps(result, default=str, ensure_ascii=False)
    return text if len(text) <= SUMMARY_CHARS else text[:SUMMARY_CHARS - 1] + "…"


class Toolbox:
    def __init__(self, allowed: list[str], tools: dict[str, Tool]):
        unknown = [a for a in allowed if a not in tools]
        if unknown:
            raise ValueError(f"allow-list names tools that do not exist: {unknown}")
        self.allowed = list(allowed)
        self.tools = tools

    def specs(self) -> list[dict]:
        return [self.tools[n].spec() for n in self.allowed]

    def call(self, name: str, args: dict) -> tuple[bool, Any]:
        """Returns (allowed, result). A refused call has result {"refused": ...} and is logged."""
        if name not in self.allowed:
            log_event("REFUSAL", "agent_tool_refused", {"tool": name, "args": args}, {"refused": True})
            return False, {"refused": f"The tool '{name}' is not available to you."}
        tool = self.tools[name]
        declared = {k: v for k, v in (args or {}).items() if k in tool.params}   # small models add arguments a tool never took
        try:
            return True, call_audited("TOOL_CALL", name, tool.fn, **declared)
        except LogIntegrityError:
            raise
        except Exception as e:      # bad arguments or a failing tool: the model is told, the run goes on
            return True, {"error": f"{type(e).__name__}: {e}"}

"""The agent toolbox (spec 006). Tools are served by the MCP tool server; an agent may call only the tools in its allow-list.
Anything else is refused, logged as a REFUSAL, and the model is told. `case_id` and `run_no` are added here: a model cannot
name another case. Every call goes through the audit wrapper, so it is logged and a replay serves it from the log."""
from __future__ import annotations

import json
from typing import Any

from loss_mit.audit.log import LogIntegrityError
from loss_mit.audit.wrap import call_audited, log_event

from .mcp_client import BOUND, ToolsUnavailable

SUMMARY_CHARS = 160


def model_view(result: Any) -> Any:
    """What a model may see of a tool result: keys that start with an underscore (untrusted text, bulky engine output) are removed."""
    if isinstance(result, dict):
        return {k: v for k, v in result.items() if not str(k).startswith("_")}
    return result


def summarize(result: Any) -> str:
    text = json.dumps(model_view(result), default=str, ensure_ascii=False)
    return text if len(text) <= SUMMARY_CHARS else text[:SUMMARY_CHARS - 1] + "…"


class Toolbox:
    def __init__(self, allowed: list[str], client: Any, case_id: str, run_no: int):
        self.allowed, self.client, self.case_id, self.run_no = list(allowed), client, case_id, int(run_no)

    def specs(self) -> list[dict]:
        return self.client.specs(self.allowed)

    def call(self, name: str, args: dict) -> tuple[bool, Any]:
        """Returns (allowed, full result). A refused call has result {"refused": ...} and is logged. The full result keeps the
        underscore keys (for the evidence ledger); show a model `model_view(result)`."""
        if name not in self.allowed:
            log_event("REFUSAL", "agent_tool_refused", {"tool": name, "args": args}, {"refused": True})
            return False, {"refused": f"The tool '{name}' is not available to you."}
        known = self.client.params(name)
        declared = {k: v for k, v in (args or {}).items() if k not in BOUND and (known is None or k in known)}
        kwargs = {**declared, "case_id": self.case_id, "run_no": self.run_no}      # what the model said about the case is ignored

        def one(**kw):
            return self.client.call(name, kw)
        try:
            return True, call_audited("TOOL_CALL", name, one, **kwargs)
        except (LogIntegrityError, ToolsUnavailable):
            raise
        except Exception as e:
            return True, {"error": f"{type(e).__name__}: {str(e)[:120]}"}

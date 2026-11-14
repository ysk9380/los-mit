"""The MCP tool server (spec 006). It serves the agents' tools over streamable HTTP on loopback and never writes.

Every tool takes `case_id` and `run_no`. The client binds both (the model never supplies them). The server opens the workflow
database read-only, answers `not_found` for an unknown or held-out case, and returns every result as a JSON object (a list is
returned as {"items": [...]}). Keys that start with an underscore are for the system only: the client keeps them in the
evidence ledger and the audit log and removes them before a result is shown to a model. They hold untrusted text and
bulky engine output."""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlparse

from loss_mit.audit.log import to_jsonable
from loss_mit.graph import settings as S
from loss_mit.workflow.store import WorkflowStore

DEFAULT_URL = "http://127.0.0.1:8765/mcp"


class NotFound(Exception):
    pass


@dataclass
class ToolContext:
    store: WorkflowStore
    settings: Any
    patterns: list[str]
    required: Any
    hardship: Any

    @classmethod
    def from_env(cls, store: WorkflowStore | None = None) -> "ToolContext":
        if store is None:
            path = S.workflow_db_path()
            if not path.exists():
                raise FileNotFoundError(f"the workflow database {path} does not exist yet: start the system with `python -m loss_mit.serve`, "
                                        "which creates it before starting the tool server")
            store = WorkflowStore(path, readonly=True)
        return cls(store=store, settings=S.load_settings(), patterns=S.load_patterns(),
                   required=S.load_required_docs(), hardship=S.load_hardship_config())


@dataclass
class CaseData:
    case_id: str
    run_no: int
    run: dict
    snapshot: dict
    docs: list[dict]
    required: list[str]

    @property
    def reference_date(self) -> str | None:
        return self.snapshot["application"]["application_received_date"]


def load_case(ctx: ToolContext, case_id: str, run_no: int) -> CaseData:
    from loss_mit.graph.tools import document_tools as T
    from loss_mit.graph.tools.case_tools import case_visible
    run = ctx.store.get_run(case_id) if case_visible(case_id) else None
    if run is None:
        raise NotFound(case_id)
    snap = ctx.store.get_kv(case_id, int(run_no), "snapshot")
    if snap is None:
        raise NotFound(case_id)
    docs = ctx.store.documents(case_id)
    req = T.required_documents([ln.get("source_document") for ln in snap["income"]],
                               snap["application"].get("hardship_reason_code"), ctx.required.model_dump())
    return CaseData(case_id, int(run_no), run, snap, docs, req)


def run_tool(ctx: ToolContext, case_id: str, run_no: int, fn: Callable[[CaseData], Any], needs_case: bool = True) -> dict:
    """One tool call: resolve the case, run the function, return a JSON object. Errors become {"error": ...}."""
    try:
        if needs_case:
            data = load_case(ctx, case_id, run_no)
        else:
            from loss_mit.graph.tools.case_tools import case_visible
            if not case_visible(case_id) or ctx.store.get_run(case_id) is None:
                raise NotFound(case_id)
            data = None
        out = fn(data)
    except NotFound:
        return {"error": "not_found"}
    except Exception as e:      # a bad argument or missing data: the agent can carry on
        return {"error": f"{type(e).__name__}: {str(e)[:120]}"}
    out = to_jsonable(out)
    return out if isinstance(out, dict) else {"items": out}


def build_app(ctx: ToolContext | None = None, host: str = "127.0.0.1", port: int = 8765):
    from mcp.server.fastmcp import FastMCP
    from .tools import documents, hardship, options, record
    ctx = ctx or ToolContext.from_env()
    app = FastMCP("loss-mit-tools", host=host, port=port)
    for module in (documents, hardship, options, record):
        module.register(app, ctx)
    return app


def address() -> tuple[str, int]:
    u = urlparse(os.environ.get("LOSS_MIT_MCP_URL") or DEFAULT_URL)
    return u.hostname or "127.0.0.1", u.port or 8765

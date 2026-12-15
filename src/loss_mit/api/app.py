"""FastAPI app (contracts/api.md). A thin layer over CaseWorkflowService; it can send nothing to a borrower."""
from __future__ import annotations

import os
import threading

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse

from loss_mit.workflow.models import DecisionIn, WorkflowError

from . import borrower as borrower_api
from . import reviewer as reviewer_api
from .schemas import ActionIn, CaseDetailOut, DocumentIn, ErrorResponse, ResumeIn, StatusOut, SubmitIn


def default_service():
    """Real service over the configured files. The agents are the only way cases are processed (spec 006), so a model and its
    endpoint are required. The tool server connection is made on first use: if it is down, a case stops with TOOLS_UNAVAILABLE."""
    from loss_mit.audit.log import AuditLog
    from loss_mit.graph import llm, settings as S
    from loss_mit.graph.agents.mcp_client import McpToolClient
    from loss_mit.graph.env import Env
    from loss_mit.graph.service import CaseWorkflowService
    from loss_mit.workflow.store import WorkflowStore
    cfg = S.load_settings().env
    for var in llm.required_settings("main"):
        if not os.environ.get(var):
            raise S.SettingsError(f"environment variable {var} is not set: agents are required (see .env.example)")
    model = llm.get_model("main")
    checker = llm.get_model("checker") if os.environ.get(cfg["checker_model"]) else None
    tools = McpToolClient(os.environ.get("LOSS_MIT_MCP_URL") or "http://127.0.0.1:8765/mcp",
                          float(os.environ.get("LOSS_MIT_MCP_TIMEOUT_S") or 10))
    env = Env(store=WorkflowStore(S.workflow_db_path()), log=AuditLog(S.audit_db_path()), model=model, checker_model=checker, tools=tools)
    return CaseWorkflowService(env, str(S.checkpoint_db_path()))


def _err(code: str, message: str, http: int, detail: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=http, content={"error": {"code": code, "message": message, "detail": detail or {}}})


def create_app(service=None) -> FastAPI:
    app = FastAPI(title="Agentic Loss Mitigation: case workflow", version="0.1.0",
                  responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse},
                             422: {"model": ErrorResponse}})
    lock = threading.RLock()  # one workflow action at a time in this process; the database unique keys cover others
    holder = {"svc": service}

    def svc():
        if holder["svc"] is None:
            holder["svc"] = default_service()
        return holder["svc"]

    @app.exception_handler(WorkflowError)
    async def _wf(_: Request, e: WorkflowError):
        return _err(e.code, e.message, e.http, e.detail)

    @app.exception_handler(RequestValidationError)
    async def _val(_: Request, e: RequestValidationError):
        import re
        code = "INVALID_DOCUMENT" if re.search(r"/cases/[^/]+/documents$", _.url.path) else "INVALID_REQUEST"
        errs = [{"loc": [str(x) for x in x_["loc"]], "msg": x_["msg"]} for x_ in e.errors()]
        return _err(code, "the request is not valid", 422, {"errors": errs})

    app.include_router(borrower_api.build_router(svc, lock))
    app.include_router(reviewer_api.build_router(svc))

    @app.post("/cases", status_code=201)
    def submit(body: SubmitIn):
        with lock:
            pc = body.plan_choices.model_dump(exclude_none=True) if body.plan_choices else {}
            return svc().submit(body.case_id, pc)

    @app.post("/cases/{case_id}/documents")
    def upload(case_id: str, body: DocumentIn):
        with lock:
            return svc().upload(case_id, body.model_dump())

    @app.post("/cases/{case_id}/resume")
    def resume(case_id: str, body: ResumeIn):
        with lock:
            return svc().resume(case_id, body.actor, body.proceed_incomplete)

    @app.post("/cases/{case_id}/rerun", response_model=StatusOut)
    def rerun(case_id: str):
        with lock:
            return svc().rerun(case_id)

    @app.get("/cases/{case_id}", response_model=CaseDetailOut)
    def get_case(case_id: str, include: str | None = None):
        out = svc().get(case_id)
        if include == "log":
            out["log"] = svc().log_entries(case_id)
        return out

    @app.get("/cases/{case_id}/log")
    def get_log(case_id: str):
        return {"case_id": case_id, "entries": svc().log_entries(case_id)}

    @app.get("/cases/{case_id}/execution", response_class=HTMLResponse, include_in_schema=False)
    def execution_graph(case_id: str):
        """The execution graph page for one case (a read-only view of the audit log; reload for the latest)."""
        from loss_mit.viewer.execution import build_page, graph_shape, summarize
        s = svc()
        entries = s.log_entries(case_id)            # refuses an unknown or held-out case like every other read
        run = s.store.get_run(case_id) or {}
        agents = [a for n in range(1, int(run.get("run_no") or 1) + 1) for a in s.store.agent_runs(case_id, n)]
        cases = summarize(entries, agents)
        if case_id not in cases:
            raise WorkflowError("CASE_NOT_FOUND", f"no recorded run for {case_id}", 404)
        nodes, edges = graph_shape(s.graph)
        return HTMLResponse(build_page(nodes, edges, cases, f"case {case_id}", "· reload the page to see the latest"))

    @app.get("/cases/{case_id}/replay")
    def replay_case(case_id: str):
        return svc().replay(case_id)

    @app.post("/cases/{case_id}/actions")
    def action(case_id: str, body: ActionIn):
        with lock:
            return svc().check_action(case_id, body.action, body.actor)

    @app.post("/cases/{case_id}/decision", response_model=StatusOut)
    def decide(case_id: str, body: DecisionIn):
        with lock:
            return svc().decide(case_id, body)

    return app


app = create_app() if os.environ.get("LOSS_MIT_API_AUTOSTART") else None

"""Reviewer endpoints (spec 004): the case list. The case detail and decisions are spec 003's endpoints."""
from __future__ import annotations

from typing import Any, Callable, Optional

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, field_validator

from .schemas import ErrorResponse

WAITING = {"AWAITING_REVIEW": "FIRST", "AWAITING_SECOND_REVIEW": "SECOND", "NEEDS_RERUN": None, "AGENT_STOPPED": None}


class CaseListEntry(BaseModel):
    case_id: str
    status: str
    step: Optional[str] = None
    outcome: Optional[str] = None
    recommended_option: Optional[str] = None
    final_outcome: Optional[str] = None
    created_at: str
    updated_at: str
    waits_on_person: bool
    stage_needed: Optional[str] = None
    open_flags: int
    checker_verdict: Optional[str] = None
    stop_reason: Optional[str] = None            # set when status is AGENT_STOPPED (spec 006)


class PaymentRow(BaseModel):
    """One month of the loan's payment schedule as recorded by the servicer: what was due and what was paid."""
    model_config = ConfigDict(extra="allow")
    due_date: str
    scheduled_pi: Optional[float] = None
    scheduled_escrow: Optional[float] = None
    scheduled_mi: Optional[float] = None
    scheduled_total: Optional[float] = None
    amount_paid: Optional[float] = None
    paid_date: Optional[str] = None
    payment_method: Optional[str] = None
    late_fee_assessed: Optional[float] = None
    status_at_month_end: Optional[str] = None
    months_delinquent_at_month_end: Optional[int] = None


class LoanView(BaseModel):
    """The loan behind a case, as the servicing record holds it (synthetic data). Field sets are open: every column of
    the record is shown. Document text is left out (it is untrusted and shown only through the case's own views)."""
    case_id: str
    loan_number: str
    case: dict[str, Any]
    loan: dict[str, Any]
    property: Optional[dict[str, Any]] = None
    borrowers: list[dict[str, Any]]
    application: dict[str, Any]
    income: list[dict[str, Any]]
    payments: list[PaymentRow]
    prior_workouts: list[dict[str, Any]]
    compliance: dict[str, Any]
    documents: list[dict[str, Any]]


DOCUMENT_TEXT = {"embedded_text_sample", "extracted_fields", "extracted_fields_json"}


def loan_view(case_id: str) -> LoanView:
    from loss_mit.data.case_repository import CaseRepository
    from loss_mit.data.reads import get_case_snapshot
    repo = CaseRepository(caller="api.reviewer")
    try:
        snap = get_case_snapshot(case_id, repo).model_dump(mode="json")
    finally:
        repo.close()
    docs = [{k: v for k, v in d.items() if k not in DOCUMENT_TEXT} for d in snap["documents"]]
    return LoanView(case_id=case_id, loan_number=str(snap["loan"]["loan_number"]), case=snap["case"], loan=snap["loan"],
                    property=snap["property"], borrowers=snap["borrowers"], application=snap["application"],
                    income=snap["income"], payments=snap["payments"], prior_workouts=snap["prior_workouts"],
                    compliance=snap["compliance"], documents=docs)


class CaseList(BaseModel):
    cases: list[CaseListEntry]


class AskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str
    question: str

    @field_validator("question")
    @classmethod
    def _question(cls, v: str) -> str:
        if not v.strip() or len(v.strip()) > 500:
            raise ValueError("a question is 1 to 500 characters")
        return v


class Citation(BaseModel):
    kind: str
    ref: str


class AskStep(BaseModel):
    n: int
    tool: Optional[str] = None
    args: dict = {}


class AskOut(BaseModel):
    answerable: bool
    answer: str
    verified: bool
    citations: list[Citation]
    steps: list[AskStep]


def _entry(store, run: dict) -> CaseListEntry:
    draft = store.draft(run["case_id"], run["draft_version"]) if run["draft_version"] else None
    open_flags = sum(1 for f in store.findings(run["case_id"], run["run_no"]) if f["requires_ack"] and not f["acknowledged_by"])
    report = store.checker_report(run["case_id"], run["draft_version"]) if draft else None
    return CaseListEntry(
        case_id=run["case_id"], status=run["status"], step=run["step"], outcome=draft["outcome"] if draft else None,
        recommended_option=draft["recommended_option"] if draft else None, final_outcome=run["final_outcome"],
        created_at=run["created_at"], updated_at=run["updated_at"], waits_on_person=run["status"] in WAITING,
        stage_needed=WAITING.get(run["status"]), open_flags=open_flags,
        checker_verdict=report["verdict"] if report else None, stop_reason=run.get("stop_reason"))


def build_router(get_svc: Callable[[], Any]) -> APIRouter:
    r = APIRouter(tags=["reviewer"], responses={422: {"model": ErrorResponse}})

    @r.get("/cases", response_model=CaseList)
    def list_cases(status: Optional[str] = None):
        store = get_svc().store
        runs = [x for x in store.list_runs() if status is None or x["status"] == status]
        waiting = [x for x in runs if x["status"] in WAITING]
        rest = [x for x in runs if x["status"] not in WAITING]
        waiting.sort(key=lambda x: (x["created_at"], x["_row"]))                       # oldest first
        rest.sort(key=lambda x: (x["updated_at"], x["_row"]), reverse=True)            # most recently changed first
        return CaseList(cases=[_entry(store, x) for x in waiting + rest])

    @r.get("/cases/{case_id}/loan", response_model=LoanView, responses={404: {"model": ErrorResponse}})
    def get_loan(case_id: str):
        """The loan record behind a case in the workflow (read-only). Unknown and held-out cases are refused."""
        from loss_mit.data.case_repository import CaseNotFound
        from loss_mit.workflow.models import WorkflowError
        get_svc()._run(case_id, "loan")             # the case must be in the workflow; a refusal is logged
        try:
            return loan_view(case_id)
        except CaseNotFound:
            raise WorkflowError("CASE_NOT_FOUND", "case not found", 404)

    @r.post("/cases/{case_id}/ask", response_model=AskOut, responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
    def ask_case(case_id: str, body: AskIn):
        from loss_mit.graph.agents.assistant import ask
        return ask(get_svc(), case_id, body.reviewer, body.question)

    return r

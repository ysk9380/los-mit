"""Borrower endpoints (spec 004, contracts/api-additions.md).

The borrower response is a separate, allow-listed model: reviewer data (rule IDs, figures, flags, the checker, letters)
never reaches the borrower's browser. Unknown loan number, held-out loan number, wrong case reference and mismatched
loan number all give the same 404. The loan number plus the case reference is the (unauthenticated) key.
"""
from __future__ import annotations

import threading
from datetime import date
from typing import Any, Callable, Optional

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, field_validator

from loss_mit.data.case_repository import CaseNotFound
from loss_mit.data.reads import find_case_by_loan_number
from loss_mit.graph import settings as S
from loss_mit.graph.prepared_documents import sample_file_name, upload_body
from loss_mit.graph.tools.case_tools import get_case_snapshot_tool
from loss_mit.graph.tools.document_tools import required_documents
from loss_mit.workflow.models import WorkflowError

from .schemas import ErrorResponse

NOT_FOUND = ("CASE_NOT_FOUND", "case not found", 404)
ERRORS = {404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}}

STATUS_TEXT = {
    "RECEIVED": ("Received", "We received your request and are checking that we have everything we need."),
    "NEEDS_MORE": ("We need more from you", "Please send the items listed below so that we can continue."),
    "UNDER_REVIEW": ("Under review", "We have everything we need. A person is reviewing your case and we will "
                                     "contact you about next steps."),
    "DECISION_MADE": ("Decision made", "A decision has been made on your case. We will contact you about next steps."),
    "NEEDS_ATTENTION": ("Something went wrong on our side", "A person has been told and will follow up with you."),
}
RUN_TO_STATUS = {"RUNNING": "RECEIVED", "AWAITING_DOCUMENTS": "NEEDS_MORE", "AWAITING_REVIEW": "UNDER_REVIEW",
                 "AWAITING_SECOND_REVIEW": "UNDER_REVIEW", "NEEDS_RERUN": "UNDER_REVIEW", "FINAL": "DECISION_MADE",
                 "AGENT_STOPPED": "RECEIVED",      # the borrower sees an ordinary "being processed" (spec 006: no agent or model details)
                 "FAILED": "NEEDS_ATTENTION"}
REASON_OF_KIND = {"MISSING": "MISSING", "STALE": "STALE", "ILLEGIBLE": "UNREADABLE"}
REQUEST_TEXT = {"MISSING": "We have not received your {label}.",
                "STALE": "Your {label} is too old. Please send a newer one.",
                "UNREADABLE": "We could not read your {label}. Please send a clearer copy."}


def label_of(document_type: str) -> str:
    return document_type.replace("_", " ").title().replace("Irs ", "IRS ").replace("Ubaf", "UBAF")


# ---- models ------------------------------------------------------------------------------------------------------
class LoanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    loan_number: str

    @field_validator("loan_number")
    @classmethod
    def _digits(cls, v: str) -> str:
        if not v.isdigit():
            raise ValueError("a loan number is digits only")
        return v


class StatementIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    hardship_reason: str
    hardship_start_date: date
    monthly_income: float
    monthly_expenses: float
    keep_home: bool

    @field_validator("monthly_income", "monthly_expenses")
    @classmethod
    def _non_negative(cls, v: float) -> float:
        if v < 0:
            raise ValueError("must not be negative")
        return v


class CreateIn(LoanIn):
    statement: StatementIn
    attach: list[str] = []


class AttachIn(LoanIn):
    document_type: str


class RequiredDocOut(BaseModel):
    document_type: str
    label: str
    sample_file_name: str


class ReasonOut(BaseModel):
    code: str
    label: str


class LookupOut(BaseModel):
    required_documents: list[RequiredDocOut]
    hardship_reasons: list[ReasonOut]
    as_of_date: str
    existing_case_ref: Optional[str] = None


class RequestOut(BaseModel):
    document_type: str
    label: str
    reason: str
    text: str


class ReceivedOut(BaseModel):
    document_type: str
    label: str


class BorrowerView(BaseModel):
    """The allow-list. Nothing else may appear in a borrower response (a test asserts the key set)."""
    model_config = ConfigDict(extra="forbid")
    case_ref: str
    status: str
    headline: str
    message: str
    requests: list[RequestOut]
    can_upload: bool
    uploadable: list[RequiredDocOut]
    received: list[ReceivedOut]


# ---- helpers -----------------------------------------------------------------------------------------------------
def _case_for(loan_number: str) -> str:
    try:
        return find_case_by_loan_number(loan_number)
    except CaseNotFound:
        raise WorkflowError(*NOT_FOUND) from None


def _required(snap: dict, cfg) -> list[str]:
    return required_documents([ln.get("source_document") for ln in snap["income"]],
                              snap["application"].get("hardship_reason_code"), cfg.model_dump())


def _view(svc, case_id: str) -> BorrowerView:
    run = svc.store.get_run(case_id)
    status = RUN_TO_STATUS[run["status"]]
    headline, message = STATUS_TEXT[status]
    snap = svc.store.get_kv(case_id, run["run_no"], "snapshot")
    seen, requests = set(), []
    for f in svc.store.findings(case_id, run["run_no"]):
        reason = REASON_OF_KIND.get(f["kind"])
        if reason and f["document_type"] and (f["document_type"], reason) not in seen:
            seen.add((f["document_type"], reason))
            lab = label_of(f["document_type"])
            requests.append(RequestOut(document_type=f["document_type"], label=lab, reason=reason,
                                       text=REQUEST_TEXT[reason].format(label=lab)))
    uploadable = []
    if status == "NEEDS_MORE" and snap:
        uploadable = [RequiredDocOut(document_type=t, label=label_of(t), sample_file_name=sample_file_name(snap, t))
                      for t in dict.fromkeys(r.document_type for r in requests)]
    asked = {r.document_type for r in requests}
    received = [ReceivedOut(document_type=d["document_type"], label=label_of(d["document_type"]))
                for d in svc.store.documents(case_id)
                if (d["received_date"] or d["extracted_fields"]) and d["document_type"] not in asked]
    return BorrowerView(case_ref=case_id, status=status, headline=headline, message=message, requests=requests,
                        can_upload=bool(uploadable), uploadable=uploadable, received=received)


def _field_error(loc: list[str], msg: str) -> WorkflowError:
    return WorkflowError("INVALID_REQUEST", "the request is not valid", 422, {"errors": [{"loc": loc, "msg": msg}]})


def build_router(get_svc: Callable[[], Any], lock: threading.RLock) -> APIRouter:
    r = APIRouter(prefix="/borrower", tags=["borrower"], responses=ERRORS)

    @r.post("/lookup", response_model=LookupOut)
    def lookup(body: LoanIn):
        svc, cfg = get_svc(), S.load_settings()
        case_id = _case_for(body.loan_number)
        snap = get_case_snapshot_tool(case_id)
        docs = [RequiredDocOut(document_type=t, label=label_of(t), sample_file_name=sample_file_name(snap, t))
                for t in _required(snap, S.load_required_docs())]
        reasons = [ReasonOut(code=c, label=c.replace("_", " ").capitalize()) for c in S.load_hardship_config().codes]
        return LookupOut(required_documents=docs, hardship_reasons=reasons, as_of_date=cfg.as_of_date.isoformat(),
                         existing_case_ref=case_id if svc.store.get_run(case_id) else None)

    @r.post("/cases", status_code=201, response_model=BorrowerView)
    def create(body: CreateIn):
        with lock:
            svc, cfg = get_svc(), S.load_settings()
            case_id = _case_for(body.loan_number)
            if svc.store.get_run(case_id):
                raise WorkflowError("RUN_EXISTS", "a case already exists for this loan", 409, {"case_ref": case_id})
            st = body.statement
            if st.hardship_start_date > cfg.as_of_date:
                raise _field_error(["body", "statement", "hardship_start_date"], "the start date cannot be in the future")
            if st.hardship_reason not in S.load_hardship_config().codes:
                raise _field_error(["body", "statement", "hardship_reason"], "choose a reason from the list")
            snap = get_case_snapshot_tool(case_id)
            needed = _required(snap, S.load_required_docs())
            docs = [upload_body(snap, t) for t in dict.fromkeys(body.attach) if t in needed]
            svc.submit(case_id, {}, seed_from_store=False, documents=docs)
            statement = st.model_dump(mode="json")
            svc.store.put_statement(case_id, statement)
            svc.log.append(case_id, "STATE", "borrower", "borrower_statement", None,
                           {"statement": statement, "attached": [d["document_type"] for d in docs]})
            return _view(svc, case_id)

    @r.get("/cases/{case_ref}", response_model=BorrowerView)
    def view(case_ref: str, loan_number: str):
        svc = get_svc()
        if not loan_number.isdigit():
            raise WorkflowError(*NOT_FOUND)
        case_id = _case_for(loan_number)
        if case_id != case_ref or svc.store.get_run(case_id) is None:
            raise WorkflowError(*NOT_FOUND)
        return _view(svc, case_id)

    @r.post("/cases/{case_ref}/documents", response_model=BorrowerView)
    def attach(case_ref: str, body: AttachIn):
        with lock:
            svc = get_svc()
            case_id = _case_for(body.loan_number)
            run = svc.store.get_run(case_id)
            if case_id != case_ref or run is None:
                raise WorkflowError(*NOT_FOUND)
            if run["status"] != "AWAITING_DOCUMENTS":
                raise WorkflowError("WRONG_STATE", "this case is closed to changes", 409)
            view_now = _view(svc, case_id)
            if body.document_type not in [u.document_type for u in view_now.uploadable]:
                raise _field_error(["body", "document_type"], "that document is not needed for this case")
            snap = svc.store.get_kv(case_id, run["run_no"], "snapshot")
            svc.upload(case_id, upload_body(snap, body.document_type))
            return _view(svc, case_id)

    return r

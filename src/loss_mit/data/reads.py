"""Plain read functions (contracts/python-api.md). Spec 003 calls these; spec 014 may wrap them as tools."""
from __future__ import annotations

from .case_repository import CaseNotFound, CaseRepository  # noqa: F401  (re-exported)
from .models import (ApplicationAsSubmitted, CaseSnapshot, CaseSummary, ComplianceDates, DocumentRecord,
                     IncomeLine, LoanFacts, BorrowerFacts, PaymentRecord, PriorWorkout, PropertyFacts)


def _repo(repo: CaseRepository | None) -> tuple[CaseRepository, bool]:
    return (repo, False) if repo else (CaseRepository(), True)


def _with(repo, fn):
    r, own = _repo(repo)
    try:
        return fn(r)
    finally:
        if own:
            r.close()


def get_loan(case_id: str, repo: CaseRepository | None = None):
    return _with(repo, lambda r: LoanFacts(**r.one("loans", case_id)))


def get_payment_history(case_id: str, repo: CaseRepository | None = None):
    return _with(repo, lambda r: [PaymentRecord(**x) for x in r.many("payment_history", case_id, "due_date")])


def get_prior_workouts(case_id: str, repo: CaseRepository | None = None):
    def f(r):
        loan = r.one("loans", case_id)
        rows = r.execute("select * from prior_workouts where loan_number=? order by effective_date, prior_workout_id",
                         (loan["loan_number"],))
        return [PriorWorkout(**x) for x in rows]
    return _with(repo, f)


def get_documents(case_id: str, repo: CaseRepository | None = None):
    return _with(repo, lambda r: [DocumentRecord.from_row(x) for x in r.many("documents", case_id, "document_id")])


def get_application_as_submitted(case_id: str, repo: CaseRepository | None = None):
    return _with(repo, lambda r: ApplicationAsSubmitted(**r.one("applications", case_id)))


def list_cases(split: str = "DEVELOPMENT", investor: str | None = None, limit: int | None = None,
               repo: CaseRepository | None = None):
    return _with(repo, lambda r: [CaseSummary(**x) for x in r.list_cases(split, investor, limit)])


def get_case_snapshot(case_id: str, repo: CaseRepository | None = None) -> CaseSnapshot:
    def f(r):
        case = r.one("cases", case_id)
        loan = r.one("loans", case_id)
        prop = r.execute("select * from properties where loan_number=?", (loan["loan_number"],))
        return CaseSnapshot(
            case=CaseSummary(**case), loan=LoanFacts(**loan),
            property=PropertyFacts(**prop[0]) if prop else None,
            borrowers=[BorrowerFacts(**x) for x in r.many("borrowers", case_id, "borrower_id")],
            application=ApplicationAsSubmitted(**r.one("applications", case_id)),
            income=[IncomeLine(**x) for x in r.many("income", case_id, "income_id")],
            payments=get_payment_history(case_id, r), prior_workouts=get_prior_workouts(case_id, r),
            documents=get_documents(case_id, r), compliance=ComplianceDates(**r.one("compliance_clock", case_id)),
        )
    return _with(repo, f)


def find_case_by_loan_number(loan_number: str, repo: CaseRepository | None = None) -> str:
    """Case id for a loan number (a visible loans column). Unknown and held-out loan numbers raise the same
    CaseNotFound (spec 004 FR-008). A non-digit input is rejected before any query."""
    if not isinstance(loan_number, str) or not loan_number.isdigit():
        raise ValueError("a loan number is digits only")

    def f(r):
        rows = r.execute("select case_id from loans where cast(loan_number as text)=?", (loan_number,))
        if not rows:
            from .access_log import hash_ref, log_access
            log_access("read_denied", hash_ref(loan_number), False, "not_found_or_sealed", r.caller)
            raise CaseNotFound(loan_number)
        try:
            r.require_case(rows[0]["case_id"])
        except CaseNotFound:  # a held-out case must look exactly like an unknown one, text included
            raise CaseNotFound(loan_number) from None
        return rows[0]["case_id"]
    return _with(repo, f)

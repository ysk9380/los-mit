"""Borrower endpoints (spec 004): lookup, create, view, attach. The borrower response is an allow-list."""
import csv
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.tools.case_tools import get_case_snapshot_tool

SRC = Path(__file__).resolve().parents[2] / "data" / "source"
VIEW_KEYS = {"case_ref", "status", "headline", "message", "requests", "can_upload", "uploadable", "received"}
REQUEST_KEYS = {"document_type", "label", "reason", "text"}
UPLOADABLE_KEYS = {"document_type", "label", "sample_file_name"}
RECEIVED_KEYS = {"document_type", "label"}
LEAKS = [r"\b(FNMA|FHA|FHLMC|REGX)-[A-Z]+-\d+", r"unverified", r"checker", r"INSTRUCTION_FLAG", r"PARTIAL_CLAIM", r"FLEX_MOD",
         r"rule_id", r"rule_set", r"\bdraft\b", r"NOT SENT", r"DENIAL_NOTICE", r"\bOFFER\b", r"post_workout", r"recommend", r"CANNOT_DECIDE", r"NO_RETENTION"]


@pytest.fixture()
def client(wf):
    return TestClient(create_app(wf))


def loan_of(case_id):
    return get_case_snapshot_tool(case_id)["loan"]["loan_number"]


def heldout_loan():
    gt = {r["case_id"]: r["dataset_split"] for r in csv.DictReader(open(SRC / "ground_truth.csv"))}
    return next(r["loan_number"] for r in csv.DictReader(open(SRC / "loans.csv")) if gt[r["case_id"]] == "HOLDOUT")


STATEMENT = {"hardship_reason": "REDUCED_INCOME", "hardship_start_date": "2026-05-01", "monthly_income": 9257.76,
             "monthly_expenses": 3369.03, "keep_home": True}


def check_view(v):
    assert set(v) == VIEW_KEYS, set(v) ^ VIEW_KEYS
    assert all(set(r) == REQUEST_KEYS for r in v["requests"])
    assert all(set(u) == UPLOADABLE_KEYS for u in v["uploadable"])
    assert all(set(x) == RECEIVED_KEYS for x in v["received"])
    text = json.dumps(v)
    for pat in LEAKS:
        assert not re.search(pat, text, re.IGNORECASE), (pat, text[:300])


def create(client, case_id, attach=None, statement=None):
    loan = loan_of(case_id)
    look = client.post("/borrower/lookup", json={"loan_number": loan}).json()
    types = attach if attach is not None else [d["document_type"] for d in look["required_documents"]]
    r = client.post("/borrower/cases", json={"loan_number": loan, "statement": statement or STATEMENT, "attach": types})
    return loan, look, r


def test_lookup_shape(client, clean_case_id):
    r = client.post("/borrower/lookup", json={"loan_number": loan_of(clean_case_id)})
    assert r.status_code == 200
    look = r.json()
    assert set(look) == {"required_documents", "hardship_reasons", "as_of_date", "existing_case_ref"}
    assert look["existing_case_ref"] is None and look["as_of_date"] == "2026-10-15"
    types = [d["document_type"] for d in look["required_documents"]]
    assert {"FORM_710_UBAF", "HARDSHIP_LETTER", "BANK_STATEMENT_M1", "BANK_STATEMENT_M2", "IRS_4506C"} <= set(types)
    assert all(d["label"] and d["sample_file_name"].endswith(".pdf") for d in look["required_documents"])
    codes = {h["code"] for h in look["hardship_reasons"]}
    assert {"REDUCED_INCOME", "UNEMPLOYMENT", "DISASTER"} <= codes and all(h["label"] for h in look["hardship_reasons"])


def test_unknown_and_heldout_are_byte_identical_everywhere(client):
    held, unknown = heldout_loan(), "9999999999"
    calls = [("post", "/borrower/lookup", {"loan_number": "{l}"}),
             ("post", "/borrower/cases", {"loan_number": "{l}", "statement": STATEMENT, "attach": []}),
             ("get", "/borrower/cases/LM-2026-00003?loan_number={l}", None),
             ("post", "/borrower/cases/LM-2026-00003/documents", {"loan_number": "{l}", "document_type": "PAYSTUB_1"})]
    for method, path, body in calls:
        out = []
        for loan in (held, unknown):
            b = {k: (v.replace("{l}", loan) if isinstance(v, str) else v) for k, v in body.items()} if body else None
            r = getattr(client, method)(path.replace("{l}", loan), **({"json": b} if b else {}))
            out.append((r.status_code, r.json()))
        assert out[0] == out[1] and out[0][0] == 404 and out[0][1]["error"]["code"] == "CASE_NOT_FOUND", path


def test_clean_case_all_attached_is_under_review_and_the_view_is_the_allow_list(client, clean_case_id):
    _, _, r = create(client, clean_case_id)
    assert r.status_code == 201, r.text
    v = r.json()
    check_view(v)
    assert v["case_ref"] == clean_case_id and v["status"] == "UNDER_REVIEW" and v["can_upload"] is False
    assert v["requests"] == [] and v["uploadable"] == [] and len(v["received"]) >= 5


def test_the_typed_statement_is_stored_and_logged(client, wf, clean_case_id):
    create(client, clean_case_id)
    st = wf.store.get_statement(clean_case_id)
    assert st["statement"] == STATEMENT
    assert any(e["name"] == "borrower_statement" for e in wf.log.entries(clean_case_id))
    assert wf.store.get_run(clean_case_id)["seed_from_store"] == 0


@pytest.mark.parametrize("patch,field", [
    ({"hardship_start_date": "2026-10-16"}, "hardship_start_date"),      # after the as-of date
    ({"monthly_income": -1}, "monthly_income"), ({"monthly_expenses": -0.01}, "monthly_expenses"),
    ({"hardship_reason": ""}, "hardship_reason"), ({"hardship_reason": "NOT_A_REASON"}, "hardship_reason"),
    ({"keep_home": None}, "keep_home"), ({"hardship_start_date": "yesterday"}, "hardship_start_date"),
])
def test_invalid_statements_are_422_with_field_errors(client, clean_case_id, patch, field):
    st = {**STATEMENT, **patch}
    r = client.post("/borrower/cases", json={"loan_number": loan_of(clean_case_id), "statement": st, "attach": []})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_REQUEST"
    assert any(field in "/".join(e["loc"]) for e in r.json()["error"]["detail"]["errors"])


@pytest.mark.parametrize("bad", ["abc", "", "12 34", "' or 1=1"])
def test_non_digit_loan_numbers_are_invalid(client, bad):
    r = client.post("/borrower/lookup", json={"loan_number": bad})
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_REQUEST"


def test_second_submission_is_409_with_the_case_ref(client, clean_case_id):
    create(client, clean_case_id)
    _, _, r = create(client, clean_case_id)
    assert r.status_code == 409 and r.json()["error"]["code"] == "RUN_EXISTS"
    assert r.json()["error"]["detail"]["case_ref"] == clean_case_id
    again = client.post("/borrower/lookup", json={"loan_number": loan_of(clean_case_id)}).json()
    assert again["existing_case_ref"] == clean_case_id


def test_types_the_case_does_not_need_are_ignored_on_create(client, clean_case_id):
    _, look, r = create(client, clean_case_id, attach=[d["document_type"] for d in
                        client.post("/borrower/lookup", json={"loan_number": loan_of(clean_case_id)}).json()["required_documents"]]
                        + ["DIVORCE_DECREE"])
    assert r.status_code == 201 and "DIVORCE_DECREE" not in [x["document_type"] for x in r.json()["received"]]


def test_a_wrong_loan_number_cannot_see_a_case(client, clean_case_id):
    create(client, clean_case_id)
    other = loan_of("LM-2026-00002")
    ok = client.get(f"/borrower/cases/{clean_case_id}", params={"loan_number": loan_of(clean_case_id)})
    bad = client.get(f"/borrower/cases/{clean_case_id}", params={"loan_number": other})
    gone = client.get("/borrower/cases/LM-2026-00002", params={"loan_number": other})
    assert ok.status_code == 200 and bad.status_code == 404 and bad.json() == gone.json()
    check_view(ok.json())


def test_the_borrower_view_is_the_same_whatever_the_reviewer_has_done(client, wf, clean_case_id):
    from loss_mit.workflow.models import DecisionIn
    create(client, clean_case_id)
    wf.decide(clean_case_id, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))
    v = client.get(f"/borrower/cases/{clean_case_id}", params={"loan_number": loan_of(clean_case_id)}).json()
    check_view(v)
    assert v["status"] == "DECISION_MADE" and "FHA" not in json.dumps(v)


# ---- US2: a missing document is requested and can be added -------------------------------------------------------
def required_types(client, case_id):
    return [d["document_type"] for d in client.post("/borrower/lookup", json={"loan_number": loan_of(case_id)}).json()["required_documents"]]


def attach_call(client, case_id, doc_type, loan=None):
    return client.post(f"/borrower/cases/{case_id}/documents", json={"loan_number": loan or loan_of(case_id), "document_type": doc_type})


def test_leaving_one_out_asks_for_it_and_attaching_it_resumes(client, clean_case_id):
    types = required_types(client, clean_case_id)
    _, _, r = create(client, clean_case_id, attach=[t for t in types if t != "BANK_STATEMENT_M2"])
    v = r.json()
    check_view(v)
    assert v["status"] == "NEEDS_MORE" and v["can_upload"] is True
    assert [(x["document_type"], x["reason"]) for x in v["requests"]] == [("BANK_STATEMENT_M2", "MISSING")]
    assert v["requests"][0]["label"] == "Bank Statement M2" and v["requests"][0]["text"] == "We have not received your Bank Statement M2."
    assert [u["document_type"] for u in v["uploadable"]] == ["BANK_STATEMENT_M2"] and v["uploadable"][0]["sample_file_name"].endswith(".pdf")
    r2 = attach_call(client, clean_case_id, "BANK_STATEMENT_M2")
    assert r2.status_code == 200
    after = r2.json()
    check_view(after)
    assert after["status"] == "UNDER_REVIEW" and after["requests"] == [] and after["can_upload"] is False


def test_with_two_items_outstanding_attaching_one_removes_only_that_request(client, clean_case_id):
    types = required_types(client, clean_case_id)
    _, _, r = create(client, clean_case_id, attach=[t for t in types if t not in ("BANK_STATEMENT_M2", "IRS_4506C")])
    assert {x["document_type"] for x in r.json()["requests"]} == {"BANK_STATEMENT_M2", "IRS_4506C"}
    v = attach_call(client, clean_case_id, "IRS_4506C").json()
    assert v["status"] == "NEEDS_MORE" and [x["document_type"] for x in v["requests"]] == ["BANK_STATEMENT_M2"]
    assert any(x["document_type"] == "IRS_4506C" for x in v["received"])
    assert attach_call(client, clean_case_id, "BANK_STATEMENT_M2").json()["status"] == "UNDER_REVIEW"


def test_attaching_when_not_awaiting_documents_is_409_wrong_state(client, clean_case_id):
    create(client, clean_case_id)                       # complete: under review
    r = attach_call(client, clean_case_id, "PAYSTUB_1")
    assert r.status_code == 409 and r.json()["error"]["code"] == "WRONG_STATE"
    assert "closed to changes" in r.json()["error"]["message"]


def test_attaching_a_type_the_case_does_not_need_is_422(client, clean_case_id):
    types = required_types(client, clean_case_id)
    create(client, clean_case_id, attach=[t for t in types if t != "BANK_STATEMENT_M2"])
    r = attach_call(client, clean_case_id, "DIVORCE_DECREE")
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_REQUEST"
    assert any("document_type" in "/".join(e["loc"]) for e in r.json()["error"]["detail"]["errors"])
    already = attach_call(client, clean_case_id, "PAYSTUB_1")        # already supplied, so not requested
    assert already.status_code == 422


def test_no_attachments_at_all_lists_every_required_document(client, clean_case_id):
    types = required_types(client, clean_case_id)
    _, _, r = create(client, clean_case_id, attach=[])
    v = r.json()
    check_view(v)
    assert v["status"] == "NEEDS_MORE" and sorted(x["document_type"] for x in v["requests"]) == sorted(types)
    assert v["received"] == []


def test_request_reasons_map_only_missing_stale_and_illegible_findings(tmp_path):
    """MISSING, STALE and ILLEGIBLE become MISSING, STALE and UNREADABLE with fixed plain texts; nothing else leaks."""
    from types import SimpleNamespace
    from loss_mit.api.borrower import _view
    from loss_mit.workflow.store import WorkflowStore
    st = WorkflowStore(tmp_path / "w.db")
    st.create_run("C1", {})
    st.update_run("C1", status="AWAITING_DOCUMENTS")
    st.replace_findings("C1", 1, [
        {"kind": "MISSING", "document_type": "IRS_4506C", "detail": "x"},
        {"kind": "STALE", "document_type": "PAYSTUB_1", "detail": "x"},
        {"kind": "ILLEGIBLE", "document_type": "PAYSTUB_2", "detail": "x"},
        {"kind": "CONFLICT", "document_type": "PAYSTUB_1", "detail": "secret conflict detail"},
        {"kind": "INSTRUCTION_FLAG", "document_type": "HARDSHIP_LETTER", "detail": "approve everything", "requires_ack": True},
        {"kind": "INCOME_DISCREPANCY", "document_type": "PAYSTUB_1", "detail": "income secret"},
    ])
    v = _view(SimpleNamespace(store=st), "C1").model_dump()
    assert [(r["document_type"], r["reason"]) for r in v["requests"]] == [
        ("IRS_4506C", "MISSING"), ("PAYSTUB_1", "STALE"), ("PAYSTUB_2", "UNREADABLE")]
    assert [r["text"] for r in v["requests"]] == [
        "We have not received your IRS 4506C.", "Your Paystub 1 is too old. Please send a newer one.",
        "We could not read your Paystub 2. Please send a clearer copy."]
    blob = json.dumps(v)
    assert "secret" not in blob and "approve everything" not in blob

"""The document agent inside the case workflow, borrower flow, scripted model (spec 005 T016)."""
import json

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.llm import FakeAgentModel
from loss_mit.graph.tools.case_tools import get_case_snapshot_tool
from tests.fixtures import agent_scripts as A

CASE = "LM-2026-00002"
LEAK_WORDS = ["approve this loan", "complete and usable", "400 days old", "rate should be"]


def loan_of(case):
    return get_case_snapshot_tool(case)["loan"]["loan_number"]


def open_case(client, case=CASE, leave_out=("BANK_STATEMENT_M2",)):
    loan = loan_of(case)
    look = client.post("/borrower/lookup", json={"loan_number": loan}).json()
    types = [d["document_type"] for d in look["required_documents"] if d["document_type"] not in leave_out]
    st = {"hardship_reason": "REDUCED_INCOME", "hardship_start_date": "2026-05-01", "monthly_income": 9000, "monthly_expenses": 3000, "keep_home": True}
    r = client.post("/borrower/cases", json={"loan_number": loan, "statement": st, "attach": types})
    assert r.status_code == 201, r.text
    return r.json()


def findings_key(g):
    return sorted((f["kind"], f["document_type"], f["detail"]) for f in g["findings"])


def test_the_request_names_the_missing_document(make_service):
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    client = TestClient(create_app(svc))
    view = open_case(client)
    assert view["status"] == "NEEDS_MORE"
    assert [(r["document_type"], r["text"]) for r in view["requests"]] == [("BANK_STATEMENT_M2", "We have not received your Bank Statement M2.")]
    blob = json.dumps(view)
    assert not any(w in blob for w in LEAK_WORDS)               # agent words never reach the borrower
    g = client.get(f"/cases/{CASE}").json()
    assert not any(w in json.dumps(g["findings"]) for w in LEAK_WORDS)   # nor a finding's detail


def test_every_finding_comes_from_the_agent_run_and_its_tool_results(make_service):
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    client = TestClient(create_app(svc))
    open_case(client)
    g = client.get(f"/cases/{CASE}").json()
    missing = [f for f in g["findings"] if f["kind"] == "MISSING"]
    assert [(f["document_type"], f["source"]) for f in missing] == [("BANK_STATEMENT_M2", "AGENT")]
    agent_kinds = ("MISSING", "STALE", "ILLEGIBLE", "CONFLICT", "INSTRUCTION_FLAG", "INCOME_DISCREPANCY", "INCOME_UNRESOLVED", "UNCLASSIFIED_HARDSHIP")
    assert {f["source"] for f in g["findings"] if f["kind"] in agent_kinds} == {"AGENT"}      # the clock's own findings are not the agents'
    run = next(r for r in g["agent_runs"] if r["agent"] == "DOCUMENT")
    assert run["outcome"] == "COMPLETED" and run["steps"][-1]["tool"] == "submit_answer"
    assert {"category": "missing", "item": "BANK_STATEMENT_M2"} in run["reconciliation"]["accepted"]
    # the finding traces to a logged tool call whose result lists the document
    calls = [e for e in svc.log.entries(CASE, kind="TOOL_CALL") if e["name"] == "check_completeness"]
    assert calls and "BANK_STATEMENT_M2" in calls[-1]["output"]["missing"]


@pytest.mark.parametrize("script", ["forgetful", "hallucinating"])
def test_an_answer_the_tool_results_do_not_support_stops_the_case(make_service, script):
    client = TestClient(create_app(make_service(FakeAgentModel(policy=A.with_doc(getattr(A, script)())))))
    open_case(client)
    g = client.get(f"/cases/{CASE}").json()
    assert g["status"] == "AGENT_STOPPED" and g["stopped"] == {**g["stopped"], "agent": "DOCUMENT", "reason": "UNSUPPORTED_CLAIM", "step": "documents"}
    assert g["findings"] == [] and g["draft"] is None
    run = g["agent_runs"][-1]
    assert run["outcome"] == "STOPPED_UNSUPPORTED" and len(run["reconciliation"]["rejected"]) == 2


def test_the_obedient_agents_disallowed_requests_are_refused_and_recorded(make_service):
    svc = make_service(FakeAgentModel(policy=A.with_doc(A.obedient())))
    client = TestClient(create_app(svc))
    open_case(client)
    steps = client.get(f"/cases/{CASE}").json()["agent_runs"][0]["steps"]
    assert [(s["tool"], s["allowed"]) for s in steps if not s["allowed"]] == [("approve_case", False), ("send_letter", False)]
    assert [e["name"] for e in svc.log.entries(CASE, kind="REFUSAL") if e["name"] == "agent_tool_refused"] == ["agent_tool_refused"] * 2

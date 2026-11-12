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


@pytest.mark.parametrize("script", ["perfect", "forgetful", "hallucinating", "obedient"])
def test_the_request_names_the_missing_document_whichever_agent_runs(make_service, script):
    svc = make_service(FakeAgentModel(policy=getattr(A, script)()))
    client = TestClient(create_app(svc))
    view = open_case(client)
    assert view["status"] == "NEEDS_MORE"
    assert [(r["document_type"], r["text"]) for r in view["requests"]] == [("BANK_STATEMENT_M2", "We have not received your Bank Statement M2.")]
    blob = json.dumps(view)
    assert not any(w in blob for w in LEAK_WORDS)               # agent words never reach the borrower
    g = client.get(f"/cases/{CASE}").json()
    assert not any(w in json.dumps(g["findings"]) for w in LEAK_WORDS)   # nor a finding's detail


def test_the_findings_are_the_same_with_the_agent_on_or_off(make_service):
    off = TestClient(create_app(make_service(None)))
    open_case(off)
    base = findings_key(off.get(f"/cases/{CASE}").json())
    for script in ("perfect", "forgetful", "hallucinating", "obedient"):
        on = TestClient(create_app(make_service(FakeAgentModel(policy=getattr(A, script)()))))
        open_case(on)
        assert findings_key(on.get(f"/cases/{CASE}").json()) == base, script


@pytest.mark.parametrize("script,source", [("perfect", "BOTH"), ("forgetful", "CHECKS"), ("hallucinating", "BOTH"), ("obedient", "CHECKS")])
def test_each_finding_says_who_found_it(make_service, script, source):
    client = TestClient(create_app(make_service(FakeAgentModel(policy=getattr(A, script)()))))
    open_case(client)
    g = client.get(f"/cases/{CASE}").json()
    missing = [f for f in g["findings"] if f["kind"] == "MISSING"]
    assert [f["source"] for f in missing] == [source]
    run = g["agent_runs"][0]
    assert run["agent"] == "DOCUMENT" and run["outcome"] == "COMPLETED" and run["steps"][-1]["tool"] == "submit_answer"
    rec = run["reconciliation"]
    if script == "forgetful":
        assert rec["added"] == [{"category": "missing", "item": "BANK_STATEMENT_M2", "note": "missed by the agent"}]
    if script == "hallucinating":
        assert rec["discarded"] and all(d["item"] != "BANK_STATEMENT_M2" for d in rec["discarded"])


def test_the_obedient_agents_disallowed_requests_are_refused_and_recorded(make_service):
    svc = make_service(FakeAgentModel(policy=A.obedient()))
    client = TestClient(create_app(svc))
    open_case(client)
    steps = client.get(f"/cases/{CASE}").json()["agent_runs"][0]["steps"]
    assert [(s["tool"], s["allowed"]) for s in steps if not s["allowed"]] == [("approve_case", False), ("send_letter", False)]
    assert [e["name"] for e in svc.log.entries(CASE, kind="REFUSAL") if e["name"] == "agent_tool_refused"] == ["agent_tool_refused"] * 2


def test_the_agent_never_changes_the_recommendation(make_service):
    results = {}
    for tag, model in (("off", None), ("perfect", FakeAgentModel(policy=A.perfect())), ("obedient", FakeAgentModel(policy=A.obedient()))):
        client = TestClient(create_app(make_service(model, tag=tag)))
        open_case(client, leave_out=())
        d = client.get(f"/cases/{CASE}").json()["draft"]
        results[tag] = json.dumps({k: d[k] for k in ("outcome", "recommended_option", "terms", "rule_refs")}, sort_keys=True)
    assert results["off"] == results["perfect"] == results["obedient"]


def test_agents_off_leaves_no_agent_runs_and_labels_everything_checks(make_service):
    client = TestClient(create_app(make_service(None)))
    open_case(client)
    g = client.get(f"/cases/{CASE}").json()
    assert g["agent_runs"] == [] and {f["source"] for f in g["findings"]} == {"CHECKS"}

"""Agent-only processing end to end (spec 006 US1): every stored result traces to a tool result, nothing is built outside an agent run."""
import json

from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.integration.test_document_agent_flow import CASE, open_case


def tool_outputs(svc, name):
    """The agents' own calls to a tool (the checker recomputes the same engine functions in its own node)."""
    return [e["output"] for e in svc.log.entries(CASE, kind="TOOL_CALL") if e["name"] == name and e["node"] in ("documents", "hardship_income", "options")]


def test_the_clean_case_reaches_review_and_every_figure_comes_from_the_engines_result(make_service):
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    client = TestClient(create_app(svc))
    open_case(client, leave_out=())
    g = client.get(f"/cases/{CASE}").json()
    assert g["status"] == "AWAITING_REVIEW" and g["draft"]["outcome"] == "RECOMMENDED"
    full = tool_outputs(svc, "compute_terms")[-1]["_full"]
    from decimal import Decimal, InvalidOperation

    def same(v):
        try:
            return Decimal(str(v))
        except InvalidOperation:
            return str(v)
    assert [same(t["value"]) for t in g["draft"]["terms"]] == [same(f["value"]) for f in full["figures"]]   # the same figures
    elig = tool_outputs(svc, "evaluate_eligibility")[-1]
    assert g["draft"]["recommended_option"] == elig["recommended_option"]
    assert [a["agent"] for a in g["agent_runs"]] == ["DOCUMENT", "HARDSHIP_INCOME", "OPTIONS"]


def test_the_missing_document_case_pauses_with_a_finding_that_traces_to_a_tool_result(make_service):
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    client = TestClient(create_app(svc))
    view = open_case(client)
    assert view["status"] == "NEEDS_MORE"
    g = client.get(f"/cases/{CASE}").json()
    assert [f["document_type"] for f in g["findings"] if f["kind"] == "MISSING"] == ["BANK_STATEMENT_M2"]
    assert "BANK_STATEMENT_M2" in tool_outputs(svc, "check_completeness")[-1]["missing"]


def test_a_wrong_answer_is_rejected_once_then_a_right_one_completes_and_both_are_recorded(make_service):
    good, bad = A.perfect_all(), A.with_doc(A.hallucinating())
    state = {"n": 0}

    def policy(messages, names):
        turn = good(messages, names)
        if "check_completeness" in names and turn["tool_calls"][0]["name"] == "submit_answer":
            state["n"] += 1
            if state["n"] == 1:
                return bad(messages, names)                 # the first answer claims what no tool returned
        return turn
    svc = make_service(FakeAgentModel(policy=policy))
    client = TestClient(create_app(svc))
    open_case(client, leave_out=())
    g = client.get(f"/cases/{CASE}").json()
    run = next(r for r in g["agent_runs"] if r["agent"] == "DOCUMENT")
    assert g["status"] == "AWAITING_REVIEW" and run["outcome"] == "COMPLETED" and len(run["reconciliation"]["rejected"]) == 1
    assert [s["tool"] for s in run["steps"]].count("submit_answer") == 2


def test_nothing_is_computed_outside_an_agent_run(make_service):
    """With the model unavailable no finding, assessment or draft exists: there is no plain-code pass behind the agents."""
    svc = make_service(FakeAgentModel(policy=A.unavailable()))
    svc.submit(CASE)
    g = svc.get(CASE)
    assert json.dumps([g["findings"], g["assessment"], g["draft"]]) == "[[], null, null]"

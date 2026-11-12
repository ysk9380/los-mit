"""What the case detail returns about agents, and what the borrower never sees (spec 005 T030)."""
import json

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.integration.test_document_agent_flow import CASE, loan_of, open_case

OUTCOMES = {"COMPLETED", "STOPPED_STEPS", "STOPPED_TIME", "STOPPED_REPEAT", "FELL_BACK_UNAVAILABLE", "FELL_BACK_INVALID", "DISABLED"}
RUN_KEYS = {"agent", "model", "outcome", "seconds", "steps", "reconciliation"}
STEP_KEYS = {"n", "tool", "args", "allowed", "result_summary", "rationale"}
VIEW_KEYS = {"case_ref", "status", "headline", "message", "requests", "can_upload", "uploadable", "received"}


def long_rationale(policy):
    def wrapped(messages, names):
        turn = policy(messages, names)
        return {**turn, "content": "x" * 500}
    return wrapped


def test_the_case_detail_has_agent_runs_in_the_documented_shape(make_service):
    client = TestClient(create_app(make_service(FakeAgentModel(policy=A.perfect(), model="scripted"))))
    open_case(client)
    runs = client.get(f"/cases/{CASE}").json()["agent_runs"]
    assert len(runs) == 1 and RUN_KEYS <= set(runs[0])
    run = runs[0]
    assert run["agent"] == "DOCUMENT" and run["model"] == "scripted" and run["outcome"] in OUTCOMES and isinstance(run["seconds"], float)
    assert all(STEP_KEYS <= set(s) for s in run["steps"]) and [s["n"] for s in run["steps"]] == list(range(1, len(run["steps"]) + 1))
    assert set(run["reconciliation"]) == {"confirmed", "added", "discarded"}


def test_the_rationale_is_never_longer_than_200_characters(make_service):
    client = TestClient(create_app(make_service(FakeAgentModel(policy=long_rationale(A.perfect())))))
    open_case(client)
    steps = client.get(f"/cases/{CASE}").json()["agent_runs"][0]["steps"]
    assert steps and all(len(s["rationale"]) <= 200 for s in steps) and max(len(s["rationale"]) for s in steps) == 200


@pytest.mark.parametrize("script,outcome", [("looping", "STOPPED_REPEAT"), ("invalid", "FELL_BACK_INVALID")])
def test_a_stopped_or_fallen_back_agent_is_reported_and_the_case_still_pauses_normally(make_service, script, outcome):
    client = TestClient(create_app(make_service(FakeAgentModel(policy=getattr(A, script)()))))
    view = open_case(client)
    assert view["status"] == "NEEDS_MORE" and [r["document_type"] for r in view["requests"]] == ["BANK_STATEMENT_M2"]
    g = client.get(f"/cases/{CASE}").json()
    assert g["agent_runs"][0]["outcome"] == outcome
    assert g["agent_runs"][0]["reconciliation"] == {"confirmed": [], "added": [], "discarded": []}
    assert {f["source"] for f in g["findings"]} == {"CHECKS"}


def test_agents_off_gives_an_empty_list(make_service):
    client = TestClient(create_app(make_service(None)))
    open_case(client)
    assert client.get(f"/cases/{CASE}").json()["agent_runs"] == []


def test_agents_disabled_by_configuration_with_a_model_attached_says_disabled(make_service, monkeypatch):
    monkeypatch.setenv("LOSS_MIT_AGENTS", "off")
    client = TestClient(create_app(make_service(FakeAgentModel(policy=A.perfect()))))
    open_case(client)
    runs = client.get(f"/cases/{CASE}").json()["agent_runs"]
    assert [(r["agent"], r["outcome"], r["steps"]) for r in runs] == [("DOCUMENT", "DISABLED", [])]


def test_the_borrower_never_sees_agent_activity(make_service):
    client = TestClient(create_app(make_service(FakeAgentModel(policy=A.obedient()))))
    view = open_case(client)
    assert set(view) == VIEW_KEYS
    blob = json.dumps(client.get(f"/borrower/cases/{CASE}", params={"loan_number": loan_of(CASE)}).json()).lower()
    for word in ("agent", "tool", "rationale", "approve_case", "reconciliation", "source", "step"):
        assert word not in blob


def test_an_unknown_or_held_out_case_gives_the_same_404_for_the_detail(make_service):
    client = TestClient(create_app(make_service(FakeAgentModel(policy=A.perfect()))))
    a, b = client.get("/cases/LM-2026-00003"), client.get("/cases/LM-0000-NOPE")
    assert a.status_code == b.status_code == 404 and a.json() == b.json()

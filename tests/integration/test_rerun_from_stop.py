"""A stopped case is re-run from the step that stopped; earlier results are kept and both attempts stay in the history (spec 006 FR-004)."""
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.integration.test_document_agent_flow import CASE, open_case


def test_after_a_stop_one_rerun_reaches_review_and_both_attempts_are_kept(make_service):
    working = FakeAgentModel(policy=A.perfect_all())
    down = {"on": True}

    def policy(messages, names):
        if down["on"]:
            raise ConnectionError("the model is not reachable")
        return A.perfect_all()(messages, names)
    svc = make_service(FakeAgentModel(policy=policy))
    client = TestClient(create_app(svc))
    open_case(client, leave_out=())                                       # a complete case
    g = client.get(f"/cases/{CASE}").json()
    assert g["status"] == "AGENT_STOPPED" and g["stopped"]["reason"] == "MODEL_UNAVAILABLE"
    down["on"] = False
    r = client.post(f"/cases/{CASE}/rerun")
    assert r.status_code == 200, r.text
    g = client.get(f"/cases/{CASE}").json()
    assert g["status"] == "AWAITING_REVIEW" and g["stopped"] is None and g["draft"]["outcome"] == "RECOMMENDED"
    attempts = [(a["agent"], a["outcome"]) for a in g["agent_runs"]]
    assert attempts[0] == ("DOCUMENT", "FELL_BACK_UNAVAILABLE") and ("DOCUMENT", "COMPLETED") in attempts
    assert [a for a in attempts if a[1] == "COMPLETED"] == [("DOCUMENT", "COMPLETED"), ("HARDSHIP_INCOME", "COMPLETED"), ("OPTIONS", "COMPLETED")]
    assert working is not None


def test_a_rerun_is_only_accepted_for_a_stopped_or_stale_case(make_service):
    client = TestClient(create_app(make_service(None)))
    open_case(client, leave_out=())
    r = client.post(f"/cases/{CASE}/rerun")
    assert r.status_code == 409 and r.json()["error"]["code"] == "WRONG_STATE"


def test_a_stopped_case_replays_to_the_same_result(make_service):
    down = {"on": True}

    def policy(messages, names):
        if down["on"]:
            raise ConnectionError("down")
        return A.perfect_all()(messages, names)
    svc = make_service(FakeAgentModel(policy=policy))
    client = TestClient(create_app(svc))
    open_case(client, leave_out=())
    down["on"] = False
    client.post(f"/cases/{CASE}/rerun")
    r = client.get(f"/cases/{CASE}/replay")
    assert r.status_code == 200 and r.json()["matches"] is True, r.text

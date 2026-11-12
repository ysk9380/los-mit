"""When an agent fails, stops or is off, the case continues on the standard path (spec 005 T035)."""
import json

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.agents.config import AgentSpec, AgentsConfig, load_agents_config
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.integration.test_document_agent_flow import CASE, findings_key, open_case

LOOKS = ("outcome", "recommended_option", "terms", "rule_refs", "citations")


def draft_key(g):
    d = g["draft"]
    return json.dumps({k: d[k] for k in LOOKS}, sort_keys=True) if d else None


def tight(**changes):
    cfg = load_agents_config()
    spec = cfg.spec("document")
    cfg.agents["document"] = AgentSpec(**{**spec.model_dump(), **changes})
    for other in ("hardship_income", "options", "assistant"):      # these tests are about the document agent alone
        cfg.agents[other] = AgentSpec(**{**cfg.spec(other).model_dump(), "enabled": False})
    return cfg


@pytest.mark.parametrize("label,policy,agents,outcome", [
    ("model unavailable", A.unavailable(), None, "FELL_BACK_UNAVAILABLE"),
    ("invalid answer twice", A.invalid(), None, "FELL_BACK_INVALID"),
    ("repeating the same call", A.looping(), None, "STOPPED_REPEAT"),
    ("the step limit", A.alternating(), tight(max_steps=4), "STOPPED_STEPS"),
    ("the time limit", A.perfect(), tight(time_limit_s=-1), "STOPPED_TIME"),
])
def test_each_failure_leaves_the_case_on_the_standard_path_with_the_reason_recorded(make_service, label, policy, agents, outcome, clean_case_id):
    base_client = TestClient(create_app(make_service(None, tag="base")))
    open_case(base_client, case=CASE, leave_out=())
    base = (draft_key(base_client.get(f"/cases/{CASE}").json()), findings_key(base_client.get(f"/cases/{CASE}").json()))
    client = TestClient(create_app(make_service(FakeAgentModel(policy=policy), tag="agent", agents=agents)))
    open_case(client, case=CASE, leave_out=())
    g = client.get(f"/cases/{CASE}").json()
    assert g["status"] == "AWAITING_REVIEW", label                       # not delayed, not blocked
    assert g["agent_runs"][0]["outcome"] == outcome, label
    assert (draft_key(g), findings_key(g)) == base, label                 # identical to the case with no agent at all
    assert g["agent_runs"][0]["reconciliation"] == {"confirmed": [], "added": [], "discarded": []}


def test_a_missing_document_case_still_pauses_with_the_right_request_when_the_agent_fails(make_service):
    client = TestClient(create_app(make_service(FakeAgentModel(policy=A.unavailable()))))
    view = open_case(client)
    assert view["status"] == "NEEDS_MORE" and view["requests"][0]["document_type"] == "BANK_STATEMENT_M2"


def test_agents_off_equals_the_case_before_this_feature(make_service, clean_case_id):
    off = TestClient(create_app(make_service(None, tag="off")))
    open_case(off, leave_out=())
    on = TestClient(create_app(make_service(FakeAgentModel(policy=A.perfect()), tag="on")))
    open_case(on, leave_out=())
    a, b = off.get(f"/cases/{CASE}").json(), on.get(f"/cases/{CASE}").json()
    assert draft_key(a) == draft_key(b) and findings_key(a) == findings_key(b)
    assert a["agent_runs"] == [] and len([r for r in b["agent_runs"] if r["agent"] == "DOCUMENT"]) == 1


def test_a_stopped_time_run_is_bounded_by_the_configured_limit(make_service):
    """The wait an agent can add is bounded by its configured time limit (checked between steps)."""
    cfg = tight(time_limit_s=0.5)
    slow_calls = []

    def policy(messages, names):
        import time
        time.sleep(0.4)
        slow_calls.append(1)
        return {"content": "", "tool_calls": [{"name": ["list_documents", "required_documents"][len(slow_calls) % 2], "args": {}}]}
    client = TestClient(create_app(make_service(FakeAgentModel(policy=policy), agents=cfg)))
    import time
    t0 = time.monotonic()
    open_case(client, leave_out=())
    assert time.monotonic() - t0 < 5.0
    assert client.get(f"/cases/{CASE}").json()["agent_runs"][0]["outcome"] == "STOPPED_TIME" and len(slow_calls) <= 3

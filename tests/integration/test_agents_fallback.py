"""When an agent cannot finish, the case stops visibly and nothing is filled in for it (spec 006 US2, FR-003 to FR-006).
There is no standard path to fall back to: the case waits in AGENT_STOPPED with the reason recorded."""
import json

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.agents.config import AgentSpec, load_agents_config
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.fixtures.agents_env import NO_MODEL, NO_TOOLS
from tests.integration.test_document_agent_flow import CASE, open_case


def tight(**changes):
    cfg = load_agents_config()
    spec = cfg.spec("document")
    cfg.agents["document"] = AgentSpec(**{**spec.model_dump(), **changes})
    return cfg


def decide(client, **kw):
    return client.post(f"/cases/{CASE}/decision", json={"reviewer": "Dana", "stage": "FIRST", "decision": "ACCEPT", "reason": "ok", **kw})


# label, model, extra make_service arguments, the attempt's outcome, the stop reason
CASES = [
    ("model unavailable", FakeAgentModel(policy=A.unavailable()), {}, "FELL_BACK_UNAVAILABLE", "MODEL_UNAVAILABLE"),
    ("no model configured", NO_MODEL, {}, "FELL_BACK_UNAVAILABLE", "MODEL_UNAVAILABLE"),
    ("invalid answer twice", FakeAgentModel(policy=A.invalid()), {}, "FELL_BACK_INVALID", "INVALID_ANSWER"),
    ("repeating the same call", FakeAgentModel(policy=A.looping()), {}, "STOPPED_REPEAT", "REPEAT"),
    ("the step limit", FakeAgentModel(policy=A.alternating()), {"agents": tight(max_steps=4)}, "STOPPED_STEPS", "STEP_LIMIT"),
    ("the time limit", FakeAgentModel(policy=A.perfect_all()), {"agents": tight(time_limit_s=-1)}, "STOPPED_TIME", "TIME_LIMIT"),
    ("unsupported claim", FakeAgentModel(policy=A.with_doc(A.forgetful())), {}, "STOPPED_UNSUPPORTED", "UNSUPPORTED_CLAIM"),
    ("tools unavailable", FakeAgentModel(policy=A.perfect_all()), {"tools": NO_TOOLS}, "TOOLS_UNAVAILABLE", "TOOLS_UNAVAILABLE"),
]


@pytest.mark.parametrize("label,model,extra,outcome,reason", CASES, ids=[c[0] for c in CASES])
def test_each_failure_stops_the_case_with_the_reason_and_fills_nothing_in(make_service, label, model, extra, outcome, reason):
    svc = make_service(model, tag="agent", **extra)
    client = TestClient(create_app(svc))
    view = open_case(client)                                           # a case with one document missing
    g = client.get(f"/cases/{CASE}").json()
    assert g["status"] == "AGENT_STOPPED", label
    assert g["stopped"]["agent"] == "DOCUMENT" and g["stopped"]["reason"] == reason and g["stopped"]["step"] == "documents", label
    assert g["findings"] == [] and g["draft"] is None and g["assessment"] is None, label      # nothing was filled in for the agent
    assert g["agent_runs"][-1]["outcome"] == outcome and g["agent_runs"][-1]["reconciliation"]["accepted"] == [], label
    assert decide(client).status_code == 409 and decide(client).json()["error"]["code"] == "WRONG_STATE"   # no decision is possible
    assert view["status"] == "RECEIVED" and not any(w in json.dumps(view).lower() for w in ("agent", "model", "tool"))   # the borrower sees "being processed"
    entry = [e for e in svc.log.entries(CASE, kind="AGENT_STOP") if (e["output"] or {}).get("case_stopped")]
    assert entry and entry[-1]["output"]["reason"] == reason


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
    g = client.get(f"/cases/{CASE}").json()
    assert g["status"] == "AGENT_STOPPED" and g["stopped"]["reason"] == "TIME_LIMIT" and len(slow_calls) <= 3

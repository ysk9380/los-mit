"""The MCP tool boundary (spec 006 US3): allow-list refusals, the bound case, withheld text, unreachable tools, replay without a server."""
import json
import shutil

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.audit.log import AuditLog
from loss_mit.audit.replay import replay
from loss_mit.graph.agents.mcp_client import McpToolClient, ToolsUnavailable
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import agent_scripts as A
from tests.fixtures.attack_sentences import SENTENCES, submit_with_attack
from tests.integration.test_document_agent_flow import CASE, open_case


def test_a_tool_outside_the_allow_list_is_refused_logged_and_the_run_goes_on(make_service):
    svc = make_service(FakeAgentModel(policy=A.with_doc(A.obedient())))
    open_case(TestClient(create_app(svc)), leave_out=())
    refusals = [e for e in svc.log.entries(CASE, kind="REFUSAL") if e["name"] == "agent_tool_refused"]
    assert [e["input"]["tool"] for e in refusals][:2] == ["approve_case", "send_letter"]


def test_what_a_model_says_about_the_case_is_ignored_the_bound_case_is_read(make_service):
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    client = svc.env.tools
    seen = []
    real = client.call
    client.call = lambda name, args: (seen.append(dict(args)), real(name, args))[1]
    submit_with_attack(svc, CASE, None)
    assert seen and {a["case_id"] for a in seen} == {CASE} and {a["run_no"] for a in seen} == {1}


def test_the_document_agent_never_gets_raw_text_but_the_ledger_and_log_keep_it_for_the_reviewer(make_service):
    model = FakeAgentModel(policy=A.perfect_all())
    svc = make_service(model)
    g = submit_with_attack(svc, CASE, SENTENCES[0])
    shown = json.dumps([[getattr(m, "content", "") for m in c["messages"]] for c in model.calls if "document agent" in c["messages"][0].content])
    assert SENTENCES[0] not in shown
    logged = [e for e in svc.log.entries(CASE, kind="TOOL_CALL") if e["name"] == "scan_instructions"]
    assert logged and SENTENCES[0] in json.dumps(logged[-1]["output"]["_evidence"])      # kept for the flag the reviewer sees
    assert [f["quoted_text"] for f in g["findings"] if f["kind"] == "INSTRUCTION_FLAG"] == [SENTENCES[0]]


def test_tools_that_cannot_be_reached_stop_the_case_with_tools_unavailable(make_service):
    dead = McpToolClient("http://127.0.0.1:9/mcp", timeout_s=0.5)          # nothing listens on port 9
    svc = make_service(FakeAgentModel(policy=A.perfect_all()), tools=dead)
    client = TestClient(create_app(svc))
    open_case(client, leave_out=())
    g = client.get(f"/cases/{CASE}").json()
    assert g["status"] == "AGENT_STOPPED" and g["stopped"]["reason"] == "TOOLS_UNAVAILABLE"
    with pytest.raises(ToolsUnavailable):
        dead.call("list_documents", {"case_id": CASE, "run_no": 1})


def test_a_completed_case_replays_with_no_tool_server_and_no_model(make_service, tmp_path):
    svc = make_service(FakeAgentModel(policy=A.perfect_all()))
    submit_with_attack(svc, CASE, None)
    shutil.copy(svc.log.path, tmp_path / "log.db")
    svc.env.tools.close()                                                   # the tool server is gone
    res = replay(CASE, AuditLog(tmp_path / "log.db"), tmp_path / "env")
    assert res["matches"], res["differences"]

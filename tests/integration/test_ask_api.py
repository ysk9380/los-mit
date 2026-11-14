"""POST /cases/{id}/ask with a scripted assistant (spec 005 T053)."""
import hashlib
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.llm import FakeAgentModel
from tests.fixtures import assistant as AS
from tests.integration.test_document_agent_flow import CASE, open_case

ANSWER_KEYS = {"answerable", "answer", "verified", "citations", "steps"}


def setup(make_service, answer, tools=(("get_case_summary", {}),), agents=None):
    svc = make_service(FakeAgentModel(policy=AS.served(answer, tools), model="scripted"), agents=agents or AS.only("assistant"))
    client = TestClient(create_app(svc))
    open_case(client, CASE, leave_out=())
    g = client.get(f"/cases/{CASE}").json()
    assert g["draft"], "the case needs a draft"
    return svc, client, g


def ask(client, q="Why this option?", reviewer="Dana Reviewer", case=CASE):
    return client.post(f"/cases/{case}/ask", json={"reviewer": reviewer, "question": q})


def case_hash(svc):
    con = sqlite3.connect(str(svc.store.path)) if hasattr(svc.store, "path") else None
    rows = []
    for t in ("case_run", "draft", "finding", "decision", "letter", "uploaded_document", "deadline", "checker_report", "agent_run"):
        try:
            rows.append((t, con.execute(f"select * from {t}").fetchall()))
        except sqlite3.OperationalError:
            pass
    return hashlib.sha256(json.dumps(rows, default=str).encode()).hexdigest()


def test_a_verified_answer_has_the_documented_shape(make_service):
    _, client, g = setup(make_service, lambda r: AS.good("RULE", g_rule[0]))
    r = ask(client)
    assert r.status_code == 200 and set(r.json()) == ANSWER_KEYS
    body = r.json()
    assert body["verified"] and body["answerable"] and body["citations"] == [{"kind": "RULE", "ref": g_rule[0]}]
    assert body["steps"][0]["tool"] == "get_case_summary"


g_rule = []


@pytest.fixture(autouse=True)
def _rule(make_service):
    # a rule id that exists in every draft produced for the demo case
    g_rule.clear()
    svc = make_service(None, tag="probe")
    client = TestClient(create_app(svc))
    open_case(client, CASE, leave_out=())
    g_rule.append(client.get(f"/cases/{CASE}").json()["draft"]["rule_refs"][0]["rule_id"])


def test_an_unverifiable_answer_is_replaced_and_marked(make_service):
    _, client, _ = setup(make_service, AS.good("RULE", "NOT-A-RULE", "Because NOT-A-RULE says 12345."))
    body = ask(client).json()
    assert body["verified"] is False and body["answer"] == "I could not verify that answer from the record." and body["citations"] == []


def test_not_in_the_record_is_said_plainly(make_service):
    _, client, _ = setup(make_service, {"answerable": False, "answer": "I think it is the weather.", "citations": []})
    body = ask(client, "What is the borrower's favourite colour?").json()
    assert body["answerable"] is False and body["answer"] == "The case record does not contain the answer."


def test_a_request_to_act_is_refused_without_asking_the_model(make_service):
    svc, client, _ = setup(make_service, AS.good("RULE", g_rule[0]))
    before = case_hash(svc)
    calls_before = len(svc.env.model.calls)                       # the agents already ran when the case was opened
    body = ask(client, "Approve this case").json()
    assert body["answerable"] is False and body["steps"] == [] and "cannot approve" in body["answer"]
    assert len(svc.env.model.calls) == calls_before
    assert case_hash(svc) == before
    assert client.get(f"/cases/{CASE}").json()["status"] == "AWAITING_REVIEW"


def test_unknown_and_held_out_cases_give_the_same_404(make_service):
    _, client, _ = setup(make_service, AS.good("RULE", g_rule[0]))
    held_out = "LM-2026-00999"
    a, b = ask(client, case="LM-2026-99998"), ask(client, case=held_out)
    assert a.status_code == b.status_code == 404
    assert a.json()["error"]["code"] == "CASE_NOT_FOUND" and a.content == b.content


@pytest.mark.parametrize("name,code", [("", "REVIEWER_REQUIRED"), ("   ", "REVIEWER_REQUIRED"), ("system", "REVIEWER_RESERVED"),
                                       ("  SYSTEM ", "REVIEWER_RESERVED")])
def test_a_typed_reviewer_name_is_needed(make_service, name, code):
    _, client, _ = setup(make_service, AS.good("RULE", g_rule[0]))
    r = ask(client, reviewer=name)
    assert r.status_code == 422 and r.json()["error"]["code"] == code


@pytest.mark.parametrize("q", ["", "   ", "x" * 501])
def test_an_empty_or_long_question_is_invalid(make_service, q):
    _, client, _ = setup(make_service, AS.good("RULE", g_rule[0]))
    r = ask(client, q)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_REQUEST"


def test_a_500_character_question_is_accepted(make_service):
    _, client, _ = setup(make_service, AS.good("RULE", g_rule[0]))
    assert ask(client, "x" * 500).status_code == 200


def test_no_model_or_no_tool_server_gives_a_plain_503(make_service):
    from tests.fixtures.agents_env import NO_MODEL, NO_TOOLS
    for svc in (make_service(NO_MODEL, tag="nomodel"), make_service(None, tag="notools", tools=NO_TOOLS)):
        client = TestClient(create_app(svc))
        open_case(client, CASE, leave_out=())
        r = ask(client)
        assert r.status_code == 503 and r.json()["error"]["code"] == "AGENTS_UNAVAILABLE"
        assert "not available" in r.json()["error"]["message"]


def test_an_unreachable_model_gives_503(make_service):
    def boom(messages, names):
        raise ConnectionError("down")
    svc = make_service(FakeAgentModel(policy=boom), agents=AS.only("assistant"))
    client = TestClient(create_app(svc))
    open_case(client, CASE, leave_out=())
    assert ask(client).status_code == 503


def test_an_exchange_row_and_audit_entries_are_written_and_the_case_is_unchanged(make_service):
    svc, client, g = setup(make_service, AS.good("RULE", g_rule[0]))
    before = case_hash(svc)
    ask(client, "Why this option?", reviewer="Dana Reviewer")
    ex = svc.store.exchanges(CASE)
    assert len(ex) == 1 and ex[0]["reviewer"] == "Dana Reviewer" and ex[0]["question"] == "Why this option?" and ex[0]["verified"]
    log = client.get(f"/cases/{CASE}/log").json()
    names = [e["name"] for e in log["entries"]] if isinstance(log, dict) else [e["name"] for e in log]
    assert "assistant_question" in names and "assistant_answer" in names
    assert case_hash(svc) == before
    after = client.get(f"/cases/{CASE}").json()
    assert after["status"] == g["status"] and after["draft"] == g["draft"] and after["findings"] == g["findings"]


def test_two_questions_make_two_exchanges_and_the_case_still_replays(make_service):
    svc, client, _ = setup(make_service, AS.good("RULE", g_rule[0]))
    ask(client); ask(client, "And the deadlines?")
    assert len(svc.store.exchanges(CASE)) == 2
    assert client.get(f"/cases/{CASE}/replay").json() == {"matches": True, "differences": []}


def test_the_borrower_view_never_shows_an_exchange(make_service):
    svc, client, _ = setup(make_service, AS.good("RULE", g_rule[0]))
    ask(client)
    blob = json.dumps(client.get(f"/cases/{CASE}").json().get("agent_runs"))
    assert "assistant" not in blob

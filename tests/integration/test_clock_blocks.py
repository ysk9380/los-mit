"""Spec 003 User Story 6: deadlines are computed in code, an overdue one needs acknowledging, and an action that
conflicts with an open protection is refused with the blocking rule (T064)."""
import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.workflow.models import DecisionIn, WorkflowError


def test_clock_runs_after_every_step(wf, clean_case_id):
    wf.submit(clean_case_id)
    names = [e["name"] for e in wf.log.entries(clean_case_id, kind="TOOL_CALL") if e["name"] == "compute_deadlines"]
    nodes_done = {e["node"] for e in wf.log.entries(clean_case_id, kind="NODE_END")}
    clock_nodes = {e["node"] for e in wf.log.entries(clean_case_id, kind="TOOL_CALL") if e["name"] == "compute_deadlines"}
    assert len(names) >= 5 and {"documents", "hardship_income", "options", "letters"} <= clock_nodes <= nodes_done | {"review"}
    d = {x["name"]: x for x in wf.get(clean_case_id)["deadlines"]}
    assert {"ACKNOWLEDGMENT", "EVALUATION"} <= set(d) and d["ACKNOWLEDGMENT"]["source_rule_id"].startswith("REGX")


def test_a_protected_sale_blocks_continuing_foreclosure_and_cites_the_rule(wf, protected_case_id):
    wf.submit(protected_case_id)
    if wf.get(protected_case_id)["status"] == "AWAITING_DOCUMENTS":
        wf.resume(protected_case_id, "intake-clerk-1", True)
    with pytest.raises(WorkflowError) as e:
        wf.check_action(protected_case_id, "CONTINUE_FORECLOSURE", "Servicing Clerk")
    assert e.value.code == "ACTION_BLOCKED" and e.value.http == 409
    blocked = e.value.detail["blocked_by"][0]
    assert blocked["deadline"] == "DUAL_TRACKING_PROTECTION" and "protection_days_before_sale" in blocked["rule"]
    logged = [x for x in wf.log.entries(protected_case_id, kind="REFUSAL") if x["name"] == "blocked_action"]
    assert logged and logged[0]["output"]["blocked_by"][0]["rule"] == blocked["rule"]
    assert wf.check_action(protected_case_id, "SEND_REQUESTED_DOCUMENT_LIST", "Servicing Clerk")["allowed"] is True


def test_action_check_needs_a_named_actor_and_is_exposed_by_the_api(wf, protected_case_id):
    c = TestClient(create_app(wf))
    c.post("/cases", json={"case_id": protected_case_id})
    if c.get(f"/cases/{protected_case_id}").json()["status"] == "AWAITING_DOCUMENTS":
        c.post(f"/cases/{protected_case_id}/resume", json={"actor": "clerk-1"})
    r = c.post(f"/cases/{protected_case_id}/actions", json={"action": "CONTINUE_FORECLOSURE", "actor": "clerk-1"})
    assert r.status_code == 409 and r.json()["error"]["code"] == "ACTION_BLOCKED"
    r2 = c.post(f"/cases/{protected_case_id}/actions", json={"action": "CONTINUE_FORECLOSURE", "actor": " "})
    assert r2.status_code == 422


def test_an_overdue_deadline_is_a_flag_the_reviewer_must_acknowledge(wf, overdue_case_id):
    wf.submit(overdue_case_id)
    if wf.get(overdue_case_id)["status"] == "AWAITING_DOCUMENTS":
        wf.resume(overdue_case_id, "intake-clerk-1", True)
    g = wf.get(overdue_case_id)
    ids = [f["id"] for f in g["findings"] if f["kind"] == "OVERDUE_DEADLINE"]
    assert ids and any(d["status"] == "OVERDUE" for d in g["deadlines"])
    with pytest.raises(WorkflowError) as e:
        wf.decide(overdue_case_id, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))
    assert e.value.code == "FLAGS_NOT_ACKNOWLEDGED" and set(ids) <= set(e.value.detail["finding_ids"])


def test_same_case_same_day_same_deadlines(wf, clean_case_id):
    wf.submit(clean_case_id)
    a = wf.get(clean_case_id)["deadlines"]
    entries = [x for x in wf.log.entries(clean_case_id, kind="TOOL_CALL") if x["name"] == "compute_deadlines"]
    assert all(e["output"] == entries[-1]["output"] for e in entries[2:])   # stable once the documents step has run
    assert a and all(r["due_date"] != "" for r in a)

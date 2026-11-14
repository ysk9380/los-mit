"""Reviewer case list and the detail additions (spec 004, US3)."""
import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app
from loss_mit.graph.tools.case_tools import get_case_snapshot_tool
from loss_mit.workflow.models import DecisionIn

ENTRY_KEYS = {"case_id", "status", "step", "outcome", "recommended_option", "final_outcome", "created_at", "updated_at",
              "waits_on_person", "stage_needed", "open_flags", "checker_verdict", "stop_reason"}


@pytest.fixture()
def client(wf):
    return TestClient(create_app(wf))


def submit(wf, cid):
    wf.submit(cid)


def test_an_empty_system_returns_an_empty_list(client):
    r = client.get("/cases")
    assert r.status_code == 200 and r.json() == {"cases": []}


def test_entries_have_the_documented_fields(client, wf, clean_case_id):
    submit(wf, clean_case_id)
    e = client.get("/cases").json()["cases"][0]
    assert set(e) == ENTRY_KEYS
    assert e["case_id"] == clean_case_id and e["status"] == "AWAITING_REVIEW" and e["outcome"] == "RECOMMENDED"
    assert e["recommended_option"] and e["waits_on_person"] is True and e["stage_needed"] == "FIRST"
    assert e["checker_verdict"] == "AGREES" and e["open_flags"] == 0 and e["final_outcome"] is None


def test_waiting_cases_come_first_oldest_first_then_the_rest(client, wf, incomplete_case_id):
    ids = ["LM-2026-00001", "LM-2026-00002", "LM-2026-00004"]
    for cid in ids:
        submit(wf, cid)
    submit(wf, incomplete_case_id)                                  # pauses for documents: not waiting on a reviewer
    wf.decide(ids[1], DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok"))   # now final
    order = [(e["case_id"], e["status"]) for e in client.get("/cases").json()["cases"]]
    waiting = [c for c, s in order if s in ("AWAITING_REVIEW", "AWAITING_SECOND_REVIEW", "NEEDS_RERUN")]
    assert waiting == [ids[0], ids[2]]                             # oldest first
    assert [s for _, s in order][:2] == ["AWAITING_REVIEW", "AWAITING_REVIEW"]
    assert {c for c, _ in order[2:]} == {ids[1], incomplete_case_id}
    assert all(e["waits_on_person"] is False for e in client.get("/cases").json()["cases"][2:])


def test_status_filter(client, wf, incomplete_case_id):
    submit(wf, "LM-2026-00001")
    submit(wf, incomplete_case_id)
    got = client.get("/cases", params={"status": "AWAITING_REVIEW"}).json()["cases"]
    assert [e["case_id"] for e in got] == ["LM-2026-00001"]


def test_stage_needed_is_second_after_a_denial_is_first_reviewed(client, wf, denial_case_id):
    submit(wf, denial_case_id)
    if wf.get(denial_case_id)["status"] == "AWAITING_DOCUMENTS":
        wf.resume(denial_case_id, "intake-clerk-1", True)
    flags = [f["id"] for f in wf.get(denial_case_id)["findings"] if f["requires_ack"]]
    wf.decide(denial_case_id, DecisionIn(reviewer="Alice", decision="ACCEPT", reason="deny", acknowledged_finding_ids=flags))
    e = next(x for x in client.get("/cases").json()["cases"] if x["case_id"] == denial_case_id)
    assert e["status"] == "AWAITING_SECOND_REVIEW" and e["stage_needed"] == "SECOND" and e["waits_on_person"] is True


def test_open_flags_count_drops_after_acknowledgement(client, wf, ack_case_id):
    submit(wf, ack_case_id)
    if wf.get(ack_case_id)["status"] == "AWAITING_DOCUMENTS":
        wf.resume(ack_case_id, "intake-clerk-1", True)
    before = next(x for x in client.get("/cases").json()["cases"] if x["case_id"] == ack_case_id)["open_flags"]
    flags = [f["id"] for f in wf.get(ack_case_id)["findings"] if f["requires_ack"]]
    assert before == len(flags) >= 1
    wf.decide(ack_case_id, DecisionIn(reviewer="Dana", decision="ACCEPT", reason="ok", acknowledged_finding_ids=flags))
    assert next(x for x in client.get("/cases").json()["cases"] if x["case_id"] == ack_case_id)["open_flags"] == 0


# ---- the detail additions ---------------------------------------------------------------------------------------
def test_a_case_not_opened_through_the_portal_has_no_statement(client, wf, clean_case_id):
    submit(wf, clean_case_id)
    g = client.get(f"/cases/{clean_case_id}").json()
    assert g["borrower_statement"] is None and g["statement_vs_record"] == []


def open_through_portal(client, case_id, statement):
    loan = get_case_snapshot_tool(case_id)["loan"]["loan_number"]
    types = [d["document_type"] for d in client.post("/borrower/lookup", json={"loan_number": loan}).json()["required_documents"]]
    r = client.post("/borrower/cases", json={"loan_number": loan, "statement": statement, "attach": types})
    assert r.status_code == 201, r.text


def test_statement_is_compared_with_the_record_field_by_field(client, clean_case_id):
    app = get_case_snapshot_tool(clean_case_id)["application"]
    same = {"hardship_reason": app["hardship_reason_code"], "hardship_start_date": app["hardship_start_date"],
            "monthly_income": float(app["stated_household_gross_monthly_income"]),
            "monthly_expenses": float(app["monthly_living_expenses"]), "keep_home": app["borrower_intent"] == "RETAIN"}
    open_through_portal(client, clean_case_id, same)
    g = client.get(f"/cases/{clean_case_id}").json()
    assert g["borrower_statement"]["statement"] == same and g["borrower_statement"]["submitted_at"]
    rows = {r["field"]: r for r in g["statement_vs_record"]}
    assert set(rows) == {"hardship_reason", "hardship_start_date", "monthly_income", "monthly_expenses", "keep_home"}
    assert all(r["matches"] for r in rows.values()), rows
    assert all(set(r) == {"field", "label", "stated", "on_record", "matches"} for r in rows.values())


def test_a_different_statement_shows_which_fields_differ(client, clean_case_id):
    app = get_case_snapshot_tool(clean_case_id)["application"]
    other = {"hardship_reason": "UNEMPLOYMENT" if app["hardship_reason_code"] != "UNEMPLOYMENT" else "DISASTER",
             "hardship_start_date": "2026-01-02", "monthly_income": float(app["stated_household_gross_monthly_income"]) + 100,
             "monthly_expenses": float(app["monthly_living_expenses"]), "keep_home": app["borrower_intent"] != "RETAIN"}
    open_through_portal(client, clean_case_id, other)
    rows = {r["field"]: r for r in client.get(f"/cases/{clean_case_id}").json()["statement_vs_record"]}
    assert not rows["hardship_reason"]["matches"] and not rows["hardship_start_date"]["matches"]
    assert not rows["monthly_income"]["matches"] and rows["monthly_expenses"]["matches"] and not rows["keep_home"]["matches"]


def test_a_stopped_case_shows_its_state_and_reason_and_waits_for_a_person(make_service):
    from fastapi.testclient import TestClient
    from loss_mit.api.app import create_app
    from loss_mit.graph.llm import FakeAgentModel
    from tests.fixtures import agent_scripts as A
    svc = make_service(FakeAgentModel(policy=A.unavailable()))
    svc.submit("LM-2026-00001")
    e = TestClient(create_app(svc)).get("/cases").json()["cases"][0]
    assert e["status"] == "AGENT_STOPPED" and e["stop_reason"] == "MODEL_UNAVAILABLE" and e["waits_on_person"] is True and e["stage_needed"] is None

"""The reviewer's three choices at API level, on three separate cases, mirroring the demo (spec 004, US4)."""
import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app


@pytest.fixture()
def client(wf):
    return TestClient(create_app(wf))


def open_case(client, cid):
    client.post("/cases", json={"case_id": cid})
    return client.get(f"/cases/{cid}").json()


def decide(client, cid, **kw):
    body = {"reviewer": "Dana Reviewer", "stage": "FIRST", "decision": "ACCEPT", "reason": "Reviewed the figures.",
            "acknowledged_finding_ids": [], **kw}
    return client.post(f"/cases/{cid}/decision", json=body)


def test_approve_edit_and_reject_on_three_separate_cases(client, clean_case_id, edit_and_reject_ids):
    multi_option_case_id, third = edit_and_reject_ids
    assert len({clean_case_id, multi_option_case_id, third}) == 3
    # approve
    g = open_case(client, clean_case_id)
    r = decide(client, clean_case_id)
    assert r.status_code == 200 and r.json()["status"] == "FINAL"
    a = client.get(f"/cases/{clean_case_id}").json()
    assert a["final_outcome"] == f"OPTION:{g['draft']['recommended_option']}"
    assert [(x["reviewer"], x["stage"], x["decision"]) for x in a["reviews"]] == [("Dana Reviewer", "FIRST", "ACCEPT")]
    assert a["reviews"][0]["reason"] == "Reviewed the figures." and a["reviews"][0]["created_at"]
    # edit: choose another option the engine found eligible
    g2 = open_case(client, multi_option_case_id)
    other = next(o for o in g2["draft"]["detail"]["eligible_options"] if o != g2["draft"]["recommended_option"])
    r2 = decide(client, multi_option_case_id, decision="CHANGE_OPTION", chosen_option=other, reason="A better fit.")
    assert r2.status_code == 200 and r2.json()["status"] == "FINAL"
    b = client.get(f"/cases/{multi_option_case_id}").json()
    assert b["final_outcome"] == f"OPTION:{other}" and b["reviews"][0]["chosen_option"] == other
    # reject: a denial of the request, so it waits for a second reviewer
    open_case(client, third)
    r3 = decide(client, third, decision="REJECT", reason="Not suitable.")
    assert r3.status_code == 200 and r3.json()["status"] == "AWAITING_SECOND_REVIEW"
    c = client.get(f"/cases/{third}").json()
    assert c["reviews"][0]["decision"] == "REJECT" and c["final_outcome"] is None


@pytest.mark.parametrize("name,code", [("", "REVIEWER_REQUIRED"), ("   ", "REVIEWER_REQUIRED"), ("System", "REVIEWER_RESERVED"),
                                       ("checker", "REVIEWER_RESERVED")])
def test_blank_and_system_names_are_refused_and_nothing_changes(client, clean_case_id, name, code):
    before = open_case(client, clean_case_id)
    r = decide(client, clean_case_id, reviewer=name)
    assert r.status_code == 422 and r.json()["error"]["code"] == code
    after = client.get(f"/cases/{clean_case_id}").json()
    assert after["status"] == before["status"] and after["reviews"] == []


def test_open_flags_must_be_acknowledged_and_nothing_changes_when_they_are_not(client, ack_case_id):
    g = open_case(client, ack_case_id)
    if g["status"] == "AWAITING_DOCUMENTS":
        client.post(f"/cases/{ack_case_id}/resume", json={"actor": "clerk-1"})
        g = client.get(f"/cases/{ack_case_id}").json()
    ids = [f["id"] for f in g["findings"] if f["requires_ack"]]
    r = decide(client, ack_case_id)
    assert r.status_code == 422 and r.json()["error"]["code"] == "FLAGS_NOT_ACKNOWLEDGED"
    assert set(r.json()["error"]["detail"]["finding_ids"]) == set(ids)
    assert client.get(f"/cases/{ack_case_id}").json()["reviews"] == []
    assert decide(client, ack_case_id, acknowledged_finding_ids=ids).status_code == 200

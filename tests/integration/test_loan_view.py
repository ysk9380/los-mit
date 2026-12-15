"""Reviewer loan page data: GET /cases/{case_id}/loan."""
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app


def test_loan_view_for_a_workflow_case(wf):
    wf.submit("LM-2026-00005")
    client = TestClient(create_app(service=wf))
    r = client.get("/cases/LM-2026-00005/loan")
    assert r.status_code == 200
    body = r.json()
    assert body["loan_number"] == body["loan"]["loan_number"] and body["loan"]["current_upb"] > 0
    assert len(body["payments"]) > 0 and {"due_date", "scheduled_total", "amount_paid"} <= set(body["payments"][0])
    assert [p["due_date"] for p in body["payments"]] == sorted(p["due_date"] for p in body["payments"])
    assert body["borrowers"] and body["property"]["street_address"]
    for d in body["documents"]:                                   # untrusted document text never comes back
        assert not {"embedded_text_sample", "extracted_fields", "extracted_fields_json"} & set(d)


def test_loan_view_refuses_cases_not_in_the_workflow(wf):
    client = TestClient(create_app(service=wf))
    assert client.get("/cases/LM-2026-00005/loan").status_code == 404     # exists in the data, not opened
    assert client.get("/cases/LM-2026-99999/loan").status_code == 404

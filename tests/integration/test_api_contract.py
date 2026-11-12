"""API contract (T069): every endpoint, its request and response shape, and every error code in contracts/api.md."""
import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app

SRC = Path(__file__).resolve().parents[2] / "data" / "source"


@pytest.fixture()
def client(wf):
    return TestClient(create_app(wf))


def err(r, code, http):
    assert r.status_code == http, r.text
    body = r.json()["error"]
    assert body["code"] == code and isinstance(body["message"], str) and isinstance(body["detail"], dict)
    return body


def test_route_table_has_the_documented_endpoints_and_nothing_that_sends(client):
    routes = {(m, r.path) for r in client.app.routes if hasattr(r, "methods") for m in r.methods
              if r.path.startswith("/cases")}
    assert routes >= {("POST", "/cases"), ("POST", "/cases/{case_id}/documents"), ("GET", "/cases/{case_id}"),
                      ("POST", "/cases/{case_id}/decision"), ("POST", "/cases/{case_id}/resume"),
                      ("POST", "/cases/{case_id}/rerun"), ("GET", "/cases/{case_id}/log"),
                      ("GET", "/cases/{case_id}/replay"), ("POST", "/cases/{case_id}/actions")}
    assert not [p for _, p in routes if "send" in p.lower()]


def test_unknown_and_heldout_bodies_are_byte_identical_on_every_endpoint(client):
    held = next(r["case_id"] for r in csv.DictReader(open(SRC / "ground_truth.csv")) if r["dataset_split"] == "HOLDOUT")
    doc = {"document_type": "PAYSTUB_1"}
    dec = {"reviewer": "A", "decision": "ACCEPT", "reason": "x"}
    calls = [("post", "/cases", {"case_id": "{id}"}), ("get", "/cases/{id}", None), ("get", "/cases/{id}/log", None),
             ("get", "/cases/{id}/replay", None), ("post", "/cases/{id}/documents", doc),
             ("post", "/cases/{id}/decision", dec), ("post", "/cases/{id}/rerun", None),
             ("post", "/cases/{id}/resume", {"actor": "a"}), ("post", "/cases/{id}/actions", {"action": "X", "actor": "a"})]
    for method, path, body in calls:
        out = []
        for cid in (held, "LM-0000-NOPE"):
            b = {k: (v.replace("{id}", cid) if isinstance(v, str) else v) for k, v in (body or {}).items()} if body else None
            r = getattr(client, method)(path.replace("{id}", cid), **({"json": b} if b is not None else {}))
            out.append((r.status_code, r.json()))
        assert out[0] == out[1] and out[0][0] == 404 and out[0][1]["error"]["code"] == "CASE_NOT_FOUND", path


def test_response_shapes(client, clean_case_id):
    r = client.post("/cases", json={"case_id": clean_case_id, "plan_choices": {"forbearance_months": 6}})
    assert r.status_code == 201 and {"case_id", "status", "thread_id", "step", "final_outcome"} <= set(r.json())
    g = client.get(f"/cases/{clean_case_id}").json()
    assert {"case_id", "status", "step", "draft", "findings", "deadlines", "letters", "checker", "reviews",
            "assessment"} <= set(g)
    assert {"version", "status", "outcome", "recommended_option", "terms", "citations", "rule_refs",
            "requires_second_review"} <= set(g["draft"])
    assert {"name", "value", "rule_id", "rule_set_version", "unverified"} <= set(g["draft"]["terms"][0])
    assert {"document_type", "page"} <= set(g["draft"]["citations"][0])
    assert {"name", "due_date", "status", "source_rule_id"} <= set(g["deadlines"][0])
    assert {"verdict", "checks", "model"} <= set(g["checker"])
    up = client.post(f"/cases/{clean_case_id}/documents", json={
        "document_type": "BANK_STATEMENT_M1", "document_date": "2026-09-20", "received_date": "2026-10-01",
        "page_count": 2, "ocr_confidence": 0.9, "extracted_fields": {"avg_monthly_deposits": 5.0, "page_citation": "p1"}})
    assert up.status_code == 200 and set(up.json()) == {"document_type", "replaced", "case_status"}
    assert up.json()["replaced"] is True and up.json()["case_status"] == "NEEDS_RERUN"
    assert "log" in client.get(f"/cases/{clean_case_id}?include=log").json()
    assert set(client.get(f"/cases/{clean_case_id}/replay").json()) == {"matches", "differences"}


def test_every_error_code(client, clean_case_id, denial_case_id):
    client.post("/cases", json={"case_id": clean_case_id})
    cid = clean_case_id
    err(client.post("/cases", json={"case_id": cid}), "RUN_EXISTS", 409)
    err(client.post("/cases", json={"case_id": cid, "bogus": 1}), "INVALID_REQUEST", 422)
    b = err(client.post(f"/cases/{cid}/documents", json={"document_type": "X", "received_date": "not-a-date"}),
            "INVALID_DOCUMENT", 422)
    assert b["detail"]["errors"]
    err(client.post(f"/cases/{cid}/documents", json={"document_type": " "}), "INVALID_DOCUMENT", 422)
    err(client.post(f"/cases/{cid}/documents", json={"document_type": "X", "ocr_confidence": 7}), "INVALID_DOCUMENT", 422)
    dec = {"reviewer": "Dana", "stage": "FIRST", "decision": "ACCEPT", "reason": "ok", "acknowledged_finding_ids": []}
    err(client.post(f"/cases/{cid}/decision", json={**dec, "reviewer": ""}), "REVIEWER_REQUIRED", 422)
    err(client.post(f"/cases/{cid}/decision", json={**dec, "reviewer": "System"}), "REVIEWER_RESERVED", 422)
    err(client.post(f"/cases/{cid}/decision", json={**dec, "reason": " "}), "REASON_REQUIRED", 422)
    err(client.post(f"/cases/{cid}/decision", json={**dec, "decision": "MAYBE"}), "INVALID_DECISION", 422)
    err(client.post(f"/cases/{cid}/decision", json={**dec, "stage": "SECOND"}), "WRONG_STATE", 409)
    err(client.post(f"/cases/{cid}/decision", json={**dec, "decision": "CHANGE_OPTION", "chosen_option": "NOPE"}),
        "OPTION_NOT_ELIGIBLE", 422)
    err(client.post(f"/cases/{cid}/resume", json={"actor": "clerk"}), "WRONG_STATE", 409)
    err(client.post(f"/cases/{cid}/rerun"), "WRONG_STATE", 409)
    # stale draft
    client.post(f"/cases/{cid}/documents", json={"document_type": "BANK_STATEMENT_M1", "document_date": "2026-09-20",
                                                 "received_date": "2026-10-01", "extracted_fields": {"page_citation": "p1"}})
    err(client.post(f"/cases/{cid}/decision", json=dec), "DRAFT_STALE", 409)
    # unacknowledged flags, same reviewer
    client.post("/cases", json={"case_id": denial_case_id})
    if client.get(f"/cases/{denial_case_id}").json()["status"] == "AWAITING_DOCUMENTS":
        client.post(f"/cases/{denial_case_id}/resume", json={"actor": "clerk"})
    flags = [f["id"] for f in client.get(f"/cases/{denial_case_id}").json()["findings"] if f["requires_ack"]]
    if flags:
        b = err(client.post(f"/cases/{denial_case_id}/decision", json=dec), "FLAGS_NOT_ACKNOWLEDGED", 422)
        assert set(b["detail"]["finding_ids"]) == set(flags)
    dd = {**dec, "acknowledged_finding_ids": flags}
    assert client.post(f"/cases/{denial_case_id}/decision", json=dd).json()["status"] == "AWAITING_SECOND_REVIEW"
    err(client.post(f"/cases/{denial_case_id}/decision", json={**dd, "stage": "SECOND", "reviewer": " dana "}),
        "SAME_REVIEWER", 403)


def test_a_refused_request_changes_nothing_but_adds_one_refusal(client, wf, clean_case_id):
    client.post("/cases", json={"case_id": clean_case_id})
    before_state = client.get(f"/cases/{clean_case_id}").json()
    n = len(wf.log.entries(clean_case_id))
    client.post(f"/cases/{clean_case_id}/decision", json={"reviewer": "", "decision": "ACCEPT", "reason": "x"})
    after = wf.log.entries(clean_case_id)
    assert len(after) == n + 1 and after[-1]["kind"] == "REFUSAL"
    assert client.get(f"/cases/{clean_case_id}").json() == before_state

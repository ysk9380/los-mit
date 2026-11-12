import pytest
from fastapi.testclient import TestClient

from loss_mit.api.app import create_app


@pytest.fixture()
def client(wf):
    return TestClient(create_app(wf))


def test_submit_and_get_shape(client, clean_case_id):
    r = client.post("/cases", json={"case_id": clean_case_id})
    assert r.status_code == 201 and r.json()["status"] == "AWAITING_REVIEW"
    g = client.get(f"/cases/{clean_case_id}").json()
    assert {"case_id", "status", "step", "draft", "findings", "deadlines", "letters", "checker", "reviews"} <= set(g)
    assert g["draft"]["terms"][0]["rule_set_version"]


def test_second_submit_is_409(client, clean_case_id):
    client.post("/cases", json={"case_id": clean_case_id})
    r = client.post("/cases", json={"case_id": clean_case_id})
    assert r.status_code == 409 and r.json()["error"]["code"] == "RUN_EXISTS"


def test_unknown_and_heldout_are_identical(client, built_env):
    import csv
    from pathlib import Path
    gt = list(csv.DictReader(open(Path("data/source/ground_truth.csv"))))
    held = next(r["case_id"] for r in gt if r["dataset_split"] == "HOLDOUT")
    a = client.post("/cases", json={"case_id": held})
    b = client.post("/cases", json={"case_id": "LM-0000-NOPE"})
    assert a.status_code == b.status_code == 404 and a.json() == b.json()
    assert client.get(f"/cases/{held}").json() == client.get("/cases/LM-0000-NOPE").json()
